import asyncio
from fastapi import APIRouter, Depends, HTTPException, Request
from .dependencies import get_agent_service, get_request_context
from wms_agent.apps.warehouse.models.request_context import RequestContext
from .dto.agent_stream_request import AgentStreamRequest
from wms_agent.apps.warehouse.agent.service import AgentService

router = APIRouter(prefix="/api/agent", tags=["Warehouse Agent"])


@router.post("/kb")
async def knowledge(request: Request, body: AgentStreamRequest, service: AgentService = Depends(get_agent_service),
                    request_context: RequestContext | None = Depends(get_request_context)):
    from wms_agent.security.context import allowed
    from wms_agent.apps.knowledge.rag import ingest, prepare, rank
    from wms_agent.apps.knowledge.splitting import config
    from wms_agent.apps.knowledge import semantic
    data = await request.json()
    action, payload = data.get("action"), data.get("payload", {})
    if not request_context or not allowed("inventory:read" if action in ("feedback","reference") else "admin:knowledge"):
        raise HTTPException(403)
    if action == "feedback":
        from wms_agent.security.publication import public
        payload = public(payload)
    if action not in ("reference", "feedback", "issues", "resolve", "bases", "versions", "chunks", "usage", "create", "toggle", "acl", "roles", "upload",
                      "publish", "withdraw", "edit", "search", "build-index","preview","strategies",
                      "save-strategy","source","compare","vector-status") or not isinstance(payload, dict):
        raise HTTPException(400)
    try:
        if action == "reference":
            from fastapi.responses import JSONResponse
            fields = ("base","title","rev","seq","mode")
            if (set(payload) != set(fields) or payload["mode"] not in ("preview","download")
                    or any(type(payload[k]) is not int or payload[k] < 1 for k in ("rev","seq"))
                    or any(not isinstance(payload[k],str) or not payload[k] for k in ("base","title"))):
                raise ValueError("引用参数无效")
            return JSONResponse(await service.rag.call(action,payload), headers={"Cache-Control":"no-store"})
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
                payload=dict(await asyncio.to_thread(prepare,payload,source[0]["pages"]),sourceRev=payload["rev"])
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
