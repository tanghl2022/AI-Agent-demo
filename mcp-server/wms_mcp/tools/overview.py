"""将概览的只读单据请求合并为一次 MCP 往返，Java 逐项确认权限和业务状态。"""
import asyncio
from datetime import date
from secrets import compare_digest
from typing import Literal, Any
from pydantic import BaseModel, ConfigDict, Field
from mcp.server.fastmcp import Context
from mcp.types import ToolAnnotations
import httpx
from ..trace import headers


class View(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["receipts", "shipments", "counts", "holds", "transferlog"]
    filters: dict[Literal["from","to","state"], str] = Field(max_length=3)


MAX_VIEWS = 8


async def batch(ctx, token, views, parallel):
    """无凭证、跨日、非法过滤项拒绝整批。单项上游异常不覆盖其他结果。"""
    auth = ctx.request_context.request.headers.get("authorization", "")
    if not compare_digest(auth.encode(), f"Bearer {token}".encode()) or not token:
        return {"success":False, "status":403}
    day = date.today().isoformat()
    if not 1 <= len(views) <= MAX_VIEWS or any(
        any(value != day if key != "state" else value not in {"SHORT","UNFINISHED","OVERDUE","OUTSTANDING"}
            for key,value in view.filters.items()) for view in views):
        return {"success":False, "status":400}
    client = ctx.request_context.lifespan_context.http_client
    gate = asyncio.Semaphore(parallel)

    async def fetch(view):
        try:
            async with gate:
                response = await client.get("api/wms/documents/"+view.kind, params=view.filters, headers=headers(ctx))
            if response.status_code != 200:
                return {"success":False, "status":response.status_code}
            return {"success":True, "data":response.json()}
        except (httpx.HTTPError, ValueError, TimeoutError):
            return {"success":False, "status":502}

    items = await asyncio.gather(*(fetch(view) for view in views))
    return {"success":all(item["success"] for item in items), "items":items}


def register_overview(server, settings):
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
    async def wms_overview(views: list[View], ctx: Context) -> dict[str, Any]:
        """按输入顺序返回当前仓的概览单据，保留单项错误。"""
        return await batch(ctx, settings.access_token, views, settings.batch_parallel)
