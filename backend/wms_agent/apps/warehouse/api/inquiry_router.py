from fastapi import APIRouter, Depends, HTTPException
from .dependencies import get_agent_service, get_request_context
from wms_agent.apps.warehouse.models.request_context import RequestContext
from .dto.agent_stream_request import AgentStreamRequest
from wms_agent.apps.warehouse.agent.service import AgentService

router = APIRouter(prefix="/api/agent", tags=["Warehouse Agent"])


@router.post("/health")
async def inventory_health(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                           request_context: RequestContext | None = Depends(get_request_context)):
    return await service.chat(conversation_id=body.conversation_id, message=body.message if body.message in ("跨仓调拨建议","作业分析","ABC分类") else "库存健康",
                              request_context=request_context)


@router.post("/investigate")
async def investigate(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                      context: RequestContext | None = Depends(get_request_context)):
    import re
    from wms_agent.security.context import principal
    from ..agent.trace_material import trace_material
    who = principal.get()
    if not context or not who or not who.get("_session"):
        raise HTTPException(403)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", body.message):
        raise HTTPException(400)
    return await trace_material(body.message, service.advice_reader, context,
                                (who["tenant"], who["warehouse"]), service.rag)
