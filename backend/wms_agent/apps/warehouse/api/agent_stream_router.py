import asyncio
import logging
import uuid
from contextlib import suppress
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from .dependencies import get_agent_service, get_request_context
from wms_agent.apps.warehouse.models.request_context import RequestContext
from .dto.agent_stream_request import AgentStreamRequest
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.agent.events.event_context import set_event_publisher, reset_event_publisher
from wms_agent.apps.warehouse.agent.events.event_publisher import AgentEventPublisher
from wms_agent.apps.warehouse.agent.events.event_types import AgentEventType
from wms_agent.apps.warehouse.agent.events.sse_encoder import encode_sse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent", tags=["Warehouse Agent"])


@router.post("/chat/stream")
@router.post("/chat/unified-stream", deprecated=True)
async def chat_stream(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                      request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.telemetry import trace_id
    request_id = trace_id()
    publisher = AgentEventPublisher(request_id, body.conversation_id)

    async def execute_agent():
        token = set_event_publisher(publisher)
        try:
            await publisher.publish(AgentEventType.AGENT_START, node="agent_main", status="RUNNING",
                                    data={"message": body.message})
            result = await service.chat(conversation_id=body.conversation_id, message=body.message,
                                        request_id=request_id, request_context=request_context)
            await publisher.publish(AgentEventType.DONE, node="agent_main", status=result.get("status"),
                workflow_instance_id=result.get("workflow_instance_id"),
                data={"answer": result.get("answer", ""), "intent": result.get("intent"),
                      "errorCode": result.get("error_code"),
                      **({"health": result["health"]} if result.get("health") else {}),
                      **({"activity": result["activity"]} if result.get("activity") else {})})
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Agent 流式执行失败，request_id=%s", request_id)
            await publisher.publish(AgentEventType.SYSTEM_FAILED, node="agent_main", status="SYSTEM_FAILED",
                                    data={"message": "请求执行失败，请稍后重试"})
        finally:
            reset_event_publisher(token)
            await publisher.close()

    async def events():
        task = asyncio.create_task(execute_agent())
        try:
            while (event := await publisher.queue.get()) is not None:
                yield encode_sse(event)
        finally:
            # 断开连接后等待后台任务完成清理，避免遗留悬挂任务。
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@router.post("/capabilities")
async def capabilities(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                       request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.identity import allowed
    if not request_context or not allowed("admin:ai"):
        raise HTTPException(403)
    if not service.capabilities:
        raise HTTPException(503, "未启用模型与工具监控")
    return await service.capabilities(body.message == "probe")


@router.post("/ai-settings")
async def ai_settings(request: Request, body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                      request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.identity import allowed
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


@router.post("/kb")
async def knowledge(request: Request, body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                    request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.identity import allowed
    from wms_agent.rag import ingest
    if not allowed("admin:knowledge") or not request_context:
        raise HTTPException(403)
    data = await request.json()
    action, payload = data.get("action"), data.get("payload", {})
    if action not in ("bases", "versions", "chunks", "usage", "create", "toggle", "acl", "roles", "upload",
                      "publish", "withdraw", "edit", "search", "build-index") or not isinstance(payload, dict):
        raise HTTPException(400)
    try:
        if action == "build-index":
            return await service.rag.build_index(payload.get("base"))
        if action == "upload":
            payload = await asyncio.to_thread(ingest, payload)
        if action == "search":
            return await service.rag.search(payload.get("query"), payload.get("base", ""))
        return await service.rag.call(action, payload)
    except PermissionError:
        raise HTTPException(403)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:
        raise HTTPException(503, "知识服务暂不可用")


@router.post("/health")
async def inventory_health(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                           request_context: RequestContext | None = Depends(get_request_context)):
    return await service.chat(conversation_id=body.conversation_id, message=body.message if body.message in ("跨仓调拨建议","作业分析","ABC分类") else "库存健康",
                              request_context=request_context)


@router.post("/workbench/{action}")
async def workbench(action: str, payload: dict, service: AgentService = Depends(get_agent_service)):
    from wms_agent.identity import principal
    who = principal.get()
    if not who or not who.get("_session") or not getattr(service, "workbench", None):
        raise HTTPException(403)
    if action not in {"ledger","catalog","jobs","propose","approve","reject","tasks","track","close","compare"}:
        raise HTTPException(400)
    if action in {"approve", "reject"} and payload.get("confirmed") is not True:
        raise HTTPException(400)
    try:
        result = await service.workbench(action, payload)
    except Exception:
        raise HTTPException(503, "连接中断，请查询当前状态后再操作")
    if result.get("success") is not True:
        status = result.get("status")
        raise HTTPException(status if status in (400,401,403,404,409,422) else 503)
    return result["data"]


@router.post("/investigate")
async def investigate(body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                      context: RequestContext | None = Depends(get_request_context)):
    import re
    from wms_agent.identity import principal
    from ..agent.trace_material import trace_material
    who = principal.get()
    if not context or not who or not who.get("_session"):
        raise HTTPException(403)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", body.message):
        raise HTTPException(400)
    return await trace_material(body.message, service.advice_reader, context,
                                (who["tenant"], who["warehouse"]), service.rag)
