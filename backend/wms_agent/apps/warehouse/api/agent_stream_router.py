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
    from wms_agent.telemetry import trace_id, execution_summary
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
                data={**execution_summary(), "answer": result.get("answer", ""), "intent": result.get("intent"),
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
                from wms_agent.telemetry import answer
                if event.event_type == AgentEventType.DONE:
                    answer(event.status, event.data.get("intent"), bool(event.data.get("answer")))
                elif event.event_type == AgentEventType.TOKEN and event.data.get("token"):
                    answer(None, visible=True)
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
    from wms_agent.rag import ingest, prepare, rank
    from wms_agent.splitting import config
    from wms_agent import semantic
    if not allowed("admin:knowledge") or not request_context:
        raise HTTPException(403)
    data = await request.json()
    action, payload = data.get("action"), data.get("payload", {})
    if action not in ("bases", "versions", "chunks", "usage", "create", "toggle", "acl", "roles", "upload",
                      "publish", "withdraw", "edit", "search", "build-index","preview","strategies",
                      "save-strategy","source","compare","vector-status") or not isinstance(payload, dict):
        raise HTTPException(400)
    try:
        if action=="vector-status":
            return await semantic.status(service.rag.call,payload.get("base")) if semantic.active() else {"legacy":True}
        if action == "build-index":
            return await service.rag.build_index(payload.get("base"))
        if action == "save-strategy":
            payload["config"]=config(payload.get("config"))
        if action in ("preview","upload"):
            if not all(isinstance(payload.get(k),str) and payload[k].strip() for k in ("base","title")):
                raise ValueError("请填写知识库与文档标题")
            if payload.get("useDefault"):
                templates=await service.rag.call("strategies",{"base":payload["base"]})
                payload["config"]=next((t["config"] for t in templates if t["name"]=="@default"),{})
            if payload.get("rev"):
                source=await service.rag.call("source",payload)
                if not source:
                    raise ValueError("旧版本未保留解析原文，请重新上传原文件并使用相同标题")
                payload=await asyncio.to_thread(prepare,payload,source[0]["pages"])
            else:
                payload=await asyncio.to_thread(ingest,payload)
            import hashlib
            digest=hashlib.sha256(repr(payload).encode()).hexdigest()
            if action=="preview":
                return dict(chunks=payload["chunks"],config=payload["config"],digest=digest)
            if data["payload"].get("digest") not in (None,digest):
                raise ValueError("文件或策略已变化，请重新预览")
        if action=="compare":
            query=payload.get("query")
            versions=payload.get("versions")
            if not isinstance(query,str) or not 1<=len(query.strip())<=300 or not isinstance(versions,list) or len(versions)!=2:
                raise ValueError("请选择两个版本并填写测试问题")
            results=[]
            for v in versions:
                if not isinstance(v,dict) or not isinstance(v.get("title"),str) or type(v.get("rev")) is not int:
                    raise ValueError("无效版本")
                row=dict(base=payload.get("base"),title=v["title"],rev=v["rev"])
                chunks=await service.rag.call("chunks",row)
                row["chunks"]=[dict(c,seq=i) for i,c in enumerate(chunks,1) if c["enabled"]]
                results.append(await asyncio.to_thread(rank,[row],query.strip()))
            return results
        if action == "search":
            return await service.rag.search(payload.get("query"), payload.get("base", ""))
        result=await service.rag.call(action, payload)
        if action in ("upload","edit","publish") and semantic.active():
            semantic.schedule(service.rag.call,payload,result.get("rev",payload.get("rev")))
        return result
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
