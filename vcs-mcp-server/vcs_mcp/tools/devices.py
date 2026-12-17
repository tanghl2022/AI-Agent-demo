from secrets import compare_digest
from typing import Annotated, Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from vcs_mcp.clients.vcs_client import fetch


def register_devices(server: FastMCP, token: str):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

    async def query(ctx, **kwargs):
        scope = ctx.request_context
        auth = scope.request.headers.get("authorization", "")
        if not compare_digest(auth.encode(), f"Bearer {token}".encode()):
            return {"success": False, "status": 403}
        return await fetch(scope.lifespan_context, **kwargs)

    @server.tool(annotations=read)
    async def vcs_device_overview(ctx: Context) -> dict[str, Any]:
        """只读演练仓设备概览，不能代表真实仓库。"""
        return await query(ctx)

    @server.tool(annotations=read)
    async def vcs_device_status(ctx: Context, device_id: Annotated[str, Field(pattern="^(ST|CV|AGV)[0-9]{2}$")]) -> dict[str, Any]:
        """查询一台演练设备的采集状态、任务、位置和告警。"""
        return await query(ctx, device_id=device_id)

    @server.tool(annotations=read)
    async def vcs_active_alarms(ctx: Context) -> dict[str, Any]:
        """只读演练仓活动告警。"""
        return await query(ctx, alarms=True)
