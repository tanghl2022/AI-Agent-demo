from secrets import compare_digest
from typing import Any
from mcp.server.fastmcp import Context
from mcp.types import ToolAnnotations
from wms_mcp.trace import headers


def register_proposal(server, token):
    annotations = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True)

    async def send(ctx, action, payload, signature):
        auth = ctx.request_context.request.headers.get("authorization","")
        if not compare_digest(auth.encode(), ("Bearer "+token).encode()):
            return {"error":"FORBIDDEN"}
        client = ctx.request_context.lifespan_context.http_client
        response = await client.post("api/wms/proposal/"+action, headers=headers(ctx),
                                     json=dict(payload=payload, signature=signature))
        return response.json() if response.status_code == 200 else {"error":"REJECTED"}

    @server.tool(annotations=annotations)
    async def proposal_create(payload: str, signature: str, ctx: Context) -> dict[str, Any]:
        return await send(ctx, "create", payload, signature)

    @server.tool(annotations=annotations)
    async def proposal_decide(payload: str, signature: str, ctx: Context) -> dict[str, Any]:
        return await send(ctx, "decide", payload, signature)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
    async def proposal_inspect(payload: str, signature: str, ctx: Context) -> dict[str, Any]:
        return await send(ctx, "inspect", payload, signature)
