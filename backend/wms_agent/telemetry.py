"""Per-process bounded telemetry. No prompt, identity or response bodies."""
from collections import deque
from contextvars import ContextVar
from contextlib import contextmanager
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


_stage = ContextVar("model_stage", default="other")


@contextmanager
def stage(name):
    token = _stage.set(name)
    try:
        yield
    finally:
        _stage.reset(token)


def _record(usage):
    row = current.get()
    if row is None:
        return
    part = row.setdefault("stages", {}).setdefault(
        _stage.get(), dict(calls=0, input=0, output=0, missing=0))
    valid = isinstance(usage, dict) and all(
        type(usage.get(k)) is int and usage[k] >= 0 for k in ("input_tokens", "output_tokens"))
    for bucket in (row, part):
        bucket["calls"] += 1
        if not valid:
            bucket["missing"] += 1
        else:
            bucket["input"] += usage["input_tokens"]
            bucket["output"] += usage["output_tokens"]


class Usage(BaseCallbackHandler):
    run_inline = True

    def on_llm_end(self, response, **kwargs):
        for batch in response.generations or [[]]:
            message = getattr(batch[0], "message", None) if batch else None
            _record(getattr(message, "usage_metadata", None))

    def on_llm_error(self, error, **kwargs):
        _record(None)


def totals(rows):
    counts = {key: sum(r.get(key, 0) for r in rows) for key in ("calls","input","output","missing")}
    return dict(counts, total=counts["input"] + counts["output"])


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
    stages = {}
    for row in items:
        for name, usage in row.get("stages", {}).items():
            stages.setdefault(name, []).append(usage)
    return dict(tokens=totals(items), stages={name: totals(group) for name, group in stages.items()},
                breakdown=sorted(breakdown,key=lambda item:-item["p95"]), failed_tools=sum(not t["ok"] for r in items for t in r["tools"]),
                count=len(items), p95_ms=times[ceil(len(times)*.95)-1] if times else None,
                errors=sum(r["status"] >= 400 for r in items), recent=items[-30:])
