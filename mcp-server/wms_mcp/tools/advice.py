"""Opt-in service-to-service advice tools. Never accept upstream URLs from callers."""
from secrets import compare_digest
from wms_mcp.trace import headers
from mcp.server.fastmcp import FastMCP, Context
from mcp.types import ToolAnnotations
from typing import Annotated, Any
from pydantic import Field
import httpx

Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


def health_failure(response):
    """仅投影 Java 约定的失败码和历史日期，不透传上游错误正文。"""
    from datetime import date
    body = response.json()
    code = body.get("error") if isinstance(body, dict) else None
    if code in ("HEALTH_MISSING", "HEALTH_HISTORY", "HEALTH_LOTS", "HEALTH_MANIFEST"):
        return {"success": False, "error": code}
    if code == "HEALTH_STALE" and isinstance(body.get("lastDay"), str):
        return {"success": False, "error": code, "lastDay": date.fromisoformat(body["lastDay"]).isoformat()}
    return {"success": False, "error": "UPSTREAM_ERROR"}


def valid_job_filters(filters):
    """只接受单一精确标识，禁止缺参时扩大成全仓扫描。"""
    from uuid import UUID
    if len(filters) != 1:
        return False
    key, value = next(iter(filters.items()))
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        return False
    if key == "jobId":
        try:
            return str(UUID(value)) == value.lower()
        except ValueError:
            return False
    return key in ("doc", "q")


def register_advice(server: FastMCP, access_token: str):
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False))
    async def wms_knowledge(action: str, payload: dict[str, Any], ctx: Context) -> dict[str, Any]:
        """知识中心专用接口，禁止注册为模型工具。"""
        auth = ctx.request_context.request.headers.get("authorization", "")
        if not compare_digest(auth.encode(), f"Bearer {access_token}".encode()):
            return {"success": False, "status": 403}
        if action not in {"reference", "feedback", "issues", "resolve", "corpus", "record", "policies", "policy", "configure", "evaluate", "scores", "index", "usage", "bases", "create", "toggle", "acl", "roles",
                          "versions", "chunks", "edit", "upload", "publish", "withdraw",
                          "strategies", "save-strategy", "source", "hybrid", "vector-status", "vector-pending", "vector-write"}:
            return {"success": False, "status": 400}
        client = ctx.request_context.lifespan_context.http_client
        response = await client.post(f"api/wms/knowledge/{action}", json=payload, headers=headers(ctx))
        if response.status_code != 200:
            return {"success": False, "status": response.status_code}
        return {"success": True, "data": response.json()}

    async def query(ctx, kind, code):
        auth = ctx.request_context.request.headers.get("authorization", "")
        if not compare_digest(auth.encode(), f"Bearer {access_token}".encode()):
            return {"success": False, "error": "FORBIDDEN"}
        try:
            client = ctx.request_context.lifespan_context.http_client
            response = await client.get(f"api/wms/advice/{kind}/{code}", headers=headers(ctx))
            if response.status_code == 503 and kind in ("aging", "shortage"):
                return health_failure(response)
            if response.status_code == 404:
                return {"success": False, "error": "NOT_FOUND"}
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except (httpx.HTTPError, ValueError):
            return {"success": False, "error": "UPSTREAM_ERROR"}

    @server.tool(annotations=read)
    async def wms_access(ctx: Context) -> dict[str, Any]:
        """仅查询可信请求身份在当前仓库的授权。"""
        return await query(ctx, "access", "self")

    @server.tool(annotations=read)
    async def wms_sop(code: Code, ctx: Context) -> dict[str, Any]:
        """按主题查最新已发布制度。"""
        return await query(ctx, "sop", code)

    @server.tool(annotations=read)
    async def wms_replenishment(code: Code, ctx: Context) -> dict[str, Any]:
        """查询 Java WMS 当日七天补货建议，不生成订单。"""
        return await query(ctx, "replenishment", code)

    @server.tool(annotations=read)
    async def wms_aging(code: Code, ctx: Context) -> dict[str, Any]:
        """仓库30天库龄、呆滞金额和周转。"""
        return await query(ctx, "aging", code)

    @server.tool(annotations=read)
    async def wms_activity(code: Code, ctx: Context) -> dict[str, Any]:
        """当前仓库近 30 天入库、出库、采购和盘点单行汇总。"""
        return await query(ctx, "activity", code)

    @server.tool(annotations=read)
    async def wms_decisions(code: Code, ctx: Context) -> dict[str, Any]:
        """只读查询授权仓库间调剂候选和补货缺口。"""
        return await query(ctx, "decisions", code)

    @server.tool(annotations=read)
    async def wms_shortage(code: Code, ctx: Context) -> dict[str, Any]:
        """仓库七天到货前缺口与已确认在途采购单。"""
        return await query(ctx, "shortage", code)

    async def ledger(ctx, payload):
        auth = ctx.request_context.request.headers.get("authorization", "")
        if not compare_digest(auth.encode(), f"Bearer {access_token}".encode()):
            return {"success": False, "status": 403}
        forwarded = headers(ctx)
        if not forwarded.get("X-Wms-Session"):
            return {"success": False, "status": 403}
        client = ctx.request_context.lifespan_context.http_client
        response = await client.post("api/wms/workbench/ledger", json=payload, headers=forwarded)
        if response.status_code != 200:
            return {"success": False, "status": response.status_code}
        return {"success": True, "data": response.json()}

    @server.tool(annotations=read)
    async def wms_trace(code: Code, ctx: Context) -> dict[str, Any]:
        """查询当前仓物料账实差异、异常作业和已复核流水。"""
        return await ledger(ctx, {"material": code})

    @server.tool(annotations=read)
    async def wms_documents(kind: str, filters: dict[str, Any], ctx: Context) -> dict[str, Any]:
        """只读查询当前仓的订单、预占、批次、调拨、盘点、交接和作业证据。"""
        auth = ctx.request_context.request.headers.get("authorization", "")
        if not compare_digest(auth.encode(), f"Bearer {access_token}".encode()):
            return {"success": False, "status": 403}
        if kind == "handovers":
            doc = filters.get("doc")
            if len(filters) != 1 or not isinstance(doc, str) or not doc.strip() or len(doc) > 64:
                return {"success": False, "status": 400}
        elif kind == "jobs":
            if not valid_job_filters(filters):
                return {"success": False, "status": 400}
        elif kind not in {"receipts","shipments","holds","batches","transferlog","counts"}:
            return {"success": False, "status": 400}
        elif not filters.keys() <= {"q","doc","material","lot","state","from","to","page","asc"} or any(
            not isinstance(v, (str, int, bool)) or len(str(v)) > 128 for v in filters.values()
        ):
            return {"success": False, "status": 400}
        client = ctx.request_context.lifespan_context.http_client
        response = await client.get("api/wms/documents/" + kind, params=filters, headers=headers(ctx))
        if response.status_code != 200:
            return {"success": False, "status": response.status_code}
        return {"success": True, "data": response.json()}
