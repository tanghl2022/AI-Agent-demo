"""当前仓库监控的只读 HTTP 接口。"""
from asyncio import to_thread

from fastapi import HTTPException
from starlette.responses import JSONResponse

from wms_agent.security.context import allowed, principal
from wms_agent.observability.reports import report, summary
from wms_agent.infrastructure.monitoring.repository import history


def install_monitoring_routes(app):
    @app.get("/api/ops/activity")
    async def activity(start: int, end: int, page: int = 1, user: str = "", path: str = "",
                       trace: str = "", model: str = "", intent: str = "",
                       called: bool | None = None, success: bool | None = None):
        if not allowed("monitor:read"):
            raise HTTPException(403)
        if not 0 <= start < end <= 4102444800000 or end-start > 31*86400000 or page < 1:
            raise HTTPException(422, "请选择 31 天以内的有效时间范围")
        who = principal.get()
        pool = getattr(getattr(app.state, "runtime", None), "activity_pool", None)
        rows, storage = await history(pool, app.state.traces, (who["tenant"], who["warehouse"]), start, end)
        data = await to_thread(report, rows, page, end-start <= 86400000, user=user, path=path,
                               trace=trace, model=model, intent=intent, called=called, success=success)
        return JSONResponse(dict(data, storage=storage), headers={"Cache-Control":"no-store"})

    @app.get("/api/ops/metrics")
    def metrics():
        if not allowed("monitor:read"):
            raise HTTPException(403)
        who = principal.get()
        scope = (who["tenant"], who["warehouse"])
        return summary(row for row in app.state.traces if row.get("scope") == scope)
