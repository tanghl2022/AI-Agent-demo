from fastapi import APIRouter, Depends, HTTPException, Request
from .dependencies import get_agent_service, get_request_context
from wms_agent.apps.warehouse.models.request_context import RequestContext
from .dto.agent_stream_request import AgentStreamRequest
from wms_agent.apps.warehouse.agent.service import AgentService

router = APIRouter(prefix="/api/agent", tags=["Warehouse Agent"])


@router.post("/capabilities")
async def capabilities(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                       request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.security.context import allowed
    if not request_context or not allowed("admin:ai"):
        raise HTTPException(403)
    if not service.capabilities:
        raise HTTPException(503, "未启用模型与工具监控")
    return await service.capabilities(body.message == "probe")


@router.post("/ai-settings")
async def ai_settings(request: Request, body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                      request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.security.context import allowed
    if not request_context or not allowed("admin:ai"):
        raise HTTPException(403)
    payload = (await request.json()).get("payload", {})
    if not isinstance(payload, dict):
        raise HTTPException(400)
    try:
        return await service.rag.administer(body.message, payload)
    except PermissionError:
        raise HTTPException(403)
    except ValueError:
        raise HTTPException(400, "请核对模型白名单、提示词长度和评估样例")
    except Exception:
        raise HTTPException(503, "配置服务暂不可用")
