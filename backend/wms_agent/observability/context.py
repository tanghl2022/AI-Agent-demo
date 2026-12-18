"""Technical traces scoped by tenant, warehouse and account. No prompt or response bodies."""
from datetime import datetime, timezone
from contextvars import ContextVar
from contextlib import contextmanager
from time import monotonic, time_ns
from uuid import uuid4

LIMIT = 10000


def instant(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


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


def execution_summary():
    """Expose only the current chat's own counters and fixed task labels."""
    row = current.get()
    if row is None:
        return {}
    steps = row.pop("_steps", [])
    goals = row.pop("_goals", [])
    selection = row.pop("_selection", None)
    # 只公开当前请求的调用名称、耗时和状态，不返回请求参数和凭证。
    calls = [dict(name=t["name"], ms=t["ms"], ok=t["ok"]) for t in row["tools"]
             if t.get("server") and all(k in t for k in ("name","ms","ok"))]
    card = {"card": {"version":1, "type":"execution"}} if steps else {}
    return {**card, "execution": dict(calls=row["calls"], tools=sum(bool(t.get("server")) for t in row["tools"]),
                              tokens=row["input"] + row["output"], missing=row["missing"],
                              steps=steps, **({"selection": selection} if selection and "chosen" in selection else {}), **({"mcp": calls} if calls else {}), **({"goals": goals} if goals else {}))}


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


def now():
    return time_ns() // 1_000_000


def answer(status, intent=None, visible=False):
    row = current.get()
    if row is not None:
        import re
        if visible:
            row.setdefault("first", now() - row["start"])
        if status in ("FAILED", "SYSTEM_FAILED", "BUSINESS_FAILED", "ERROR"):
            row["ok"] = False
        if isinstance(intent, str) and re.fullmatch("[A-Za-z0-9_]{1,64}", intent):
            row["intent"] = intent
