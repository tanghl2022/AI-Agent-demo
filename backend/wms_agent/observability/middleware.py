"""ASGI 请求生命周期及有界内存记录。"""
from collections import deque
from time import monotonic
from uuid import uuid4

from .context import current, now
from .usage import cost
from wms_agent.infrastructure.monitoring.repository import is_ai, save

class Monitor:
    def __init__(self, app, rows):
        self.app, self.rows = app, rows

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        row = dict(start=now(), ok=True, models=[], trace=str(uuid4()), calls=0, input=0, output=0, missing=0, tools=[], status=500)
        token = current.set(row)
        start = monotonic()

        async def forward(event):
            if event["type"] == "http.response.start":
                row["status"] = event["status"]
                event.setdefault("headers", []).append((b"x-trace-id", row["trace"].encode()))
            await send(event)
        try:
            await self.app(scope, receive, forward)
        except BaseException:
            row["ok"] = False
            raise
        finally:
            current.reset(token)
            row.pop("_runs", None)
            row.pop("_steps", None)
            row.pop("_goals", None)
            row.pop("_selection", None)
            row.update(path=getattr(scope.get("route"), "path", "unknown"),
                       ms=round(1000*(monotonic()-start)), cost=cost(row),
                       ok=row["ok"] and row["status"] < 400)
            if row.get("scope") and is_ai(row):
                runtime = getattr(scope["app"].state, "runtime", None)
                row["saved"] = await save(getattr(runtime, "activity_pool", None), row)
            self.rows.append(row)


def install_monitor(app):
    rows = deque(maxlen=500)
    app.add_middleware(Monitor, rows=rows)
    app.state.traces = rows
