"""Per-process bounded telemetry. No prompt, identity or response bodies."""
from collections import deque
from contextvars import ContextVar
from math import ceil, isfinite
from os import getenv
from time import monotonic
from uuid import uuid4
from langchain_core.callbacks import BaseCallbackHandler

current = ContextVar("meter", default=None)


async def measured(name, task):
    start = monotonic()
    ok = False
    try:
        value = await task
        ok = True
        return value
    finally:
        if current.get() is not None:
            current.get()["tools"].append(dict(name=name, ms=round((monotonic()-start)*1000), ok=ok))


def trace_id():
    return (current.get() or {}).get("trace") or str(uuid4())


class Usage(BaseCallbackHandler):
    run_inline = True

    def on_llm_end(self, response, **kwargs):
        row = current.get()
        if row is None:
            return
        for batch in response.generations:
            usage = getattr(getattr(batch[0], "message", None), "usage_metadata", None) if batch else None
            row["calls"] += 1
            if not usage:
                row["missing"] += 1
            else:
                row["input"] += usage["input_tokens"]
                row["output"] += usage["output_tokens"]

    def on_llm_error(self, error, **kwargs):
        if current.get() is not None:
            current.get()["missing"] += 1


def cost(row):
    if row["missing"]:
        return None
    try:
        rates = [float(getenv("PRICE_"+k.upper()+"_PER_MILLION", "")) for k in ("input","output")]
    except ValueError:
        return None
    if all(isfinite(v) and v >= 0 for v in rates):
        return (rates[0]*row["input"] + rates[1]*row["output"])/1e6


class Monitor:
    def __init__(self, app, rows):
        self.app, self.rows = app, rows

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        row = dict(trace=str(uuid4()), calls=0, input=0, output=0, missing=0, tools=[], status=500)
        token = current.set(row)
        start = monotonic()

        async def forward(event):
            if event["type"] == "http.response.start":
                row["status"] = event["status"]
                event.setdefault("headers", []).append((b"x-trace-id", row["trace"].encode()))
            await send(event)
        try:
            await self.app(scope, receive, forward)
        finally:
            current.reset(token)
            self.rows.append(dict(row, ms=round(1000*(monotonic()-start)), cost=cost(row)))


def install_monitor(app):
    rows = deque(maxlen=500)
    app.add_middleware(Monitor, rows=rows)
    app.state.traces = rows


def summary(rows):
    items = list(rows)
    times = sorted(r["ms"] for r in items)
    tools = {}
    for row in items:
        for tool in row["tools"]:
            tools.setdefault(tool["name"], []).append(tool)
    breakdown = []
    for name, calls in tools.items():
        durations = sorted(call["ms"] for call in calls)
        breakdown.append(dict(name=name, count=len(calls), failed=sum(not c["ok"] for c in calls),
                              p95=durations[ceil(len(calls)*.95)-1]))
    return dict(breakdown=sorted(breakdown,key=lambda item:-item["p95"]), failed_tools=sum(not t["ok"] for r in items for t in r["tools"]),
                count=len(items), p95_ms=times[ceil(len(times)*.95)-1] if times else None,
                errors=sum(r["status"] >= 400 for r in items), recent=items[-30:])
