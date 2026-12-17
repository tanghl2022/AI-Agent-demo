"""Session-only warehouse evidence. No caller-selected URL or identity."""
from secrets import compare_digest
from typing import Annotated, Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field
from wms_mcp.clients.records import Kind, fetch_records
from wms_mcp.trace import headers


async def records(ctx, token, kind, material, page):
    auth = ctx.request_context.request.headers.get("authorization", "")
    identity = headers(ctx)
    if not token or not compare_digest(auth.encode(), f"Bearer {token}".encode()) or not identity.get("X-Wms-Session"):
        return {"success": False, "status": 403}
    return await fetch_records(ctx.request_context.lifespan_context.http_client, identity, kind, material, page)


def register_records(server: FastMCP, token: str):
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
    async def wms_inventory_records(
        ctx: Context, kind: Kind,
        material: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")],
        page: Annotated[int, Field(strict=True, ge=1, le=100000)] = 1,
    ) -> dict[str, Any]:
        """按物料精确查询当前仓料箱分格、批次库存、库存流水或冻结申请。每页20条，申请记录不代表冻结余额。"""
        return await records(ctx, token, kind, material, page)
