import asyncio
import logging
from contextlib import suppress
from fastapi import APIRouter, Depends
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
    from wms_agent.observability.context import trace_id, execution_summary
    request_id = trace_id()
    publisher = AgentEventPublisher(request_id, body.conversation_id)

    async def execute_agent():
        from wms_agent.apps.knowledge.diagnostics import RetrievalTrace, active_trace

        async def emit(start, info):
            await publisher.publish(AgentEventType.TOOL_START if start else AgentEventType.TOOL_END,
                node="knowledge", status="RUNNING" if start else "SUCCESS" if info["ok"] else "FAILED",
                data=dict(specialist="知识库", toolName=info["label"], summary=info["detail"],
                          **({} if start else dict(success=info["ok"], durationMs=info["ms"]))))

        trace = RetrievalTrace(emit)
        trace_token = active_trace.set(trace)
        token = set_event_publisher(publisher)
        try:
            await publisher.publish(AgentEventType.AGENT_START, node="agent_main", status="RUNNING",
                                    data={})
            result = await service.chat(conversation_id=body.conversation_id, message=body.message,
                                        request_id=request_id, request_context=request_context)
            await publisher.publish(AgentEventType.DONE, node="agent_main", status=result.get("status"),
                workflow_instance_id=result.get("workflow_instance_id"),
                data={**trace.attach(execution_summary()), "answer": result.get("answer", ""), "intent": result.get("intent"),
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
            active_trace.reset(trace_token)
            reset_event_publisher(token)
            await publisher.close()

    async def events():
        task = asyncio.create_task(execute_agent())
        try:
            while (event := await publisher.queue.get()) is not None:
                from wms_agent.observability.context import answer
                # 仅流式发布执行进展，正文等完整终答过滤后再交付，禁止分片绕过过滤。
                if event.event_type == AgentEventType.TOKEN:
                    continue
                if event.event_type == AgentEventType.DONE:
                    answer(event.status, event.data.get("intent"), bool(event.data.get("answer")))
                elif event.event_type in (AgentEventType.SYSTEM_FAILED, AgentEventType.BUSINESS_FAILED):
                    answer("FAILED")
                yield encode_sse(event)
        finally:
            # 断开连接后等待后台任务完成清理，避免遗留悬挂任务。
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
