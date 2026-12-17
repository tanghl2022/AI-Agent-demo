import asyncio
import hmac
import json
import time
from wms_agent.security.context import principal, allowed
from .client import session
from .registry import REGISTRY


class ProposalService:
    def __init__(self, settings):
        self.cfg = settings
        self.slots = asyncio.Semaphore(8)

    async def start(self, *, thread_id, material_code, quantity):
        return await self.send("create", thread_id, material=material_code, qty=quantity)

    async def resume(self, *, thread_id, approved, approver_id, remark):
        if not principal.get() or principal.get()["sub"] != approver_id or type(approved) is not bool:
            raise ValueError("审批身份或决策无效")
        return await self.send("decide", thread_id, approved=approved, remark=remark)

    async def send(self, action, identifier, **fields):
        from wms_agent.observability.context import current, now
        start_ms = now()
        started = time.monotonic()
        result = await self._send(action,identifier,**fields)
        if current.get() is not None:
            current.get()["tools"].append(dict(name="proposal_"+action, server="WMS", start=start_ms,
                ms=round(1000*(time.monotonic()-started)),ok=result["status"]!="FAILED"))
        return result

    async def _send(self, action, identifier, **fields):
        name = "proposal_"+action
        who = principal.get()
        key = self.cfg.proposal_key.encode()
        if not who or not allowed(REGISTRY[name].permission) or len(key)<32 or not self.cfg.mcp.token:
            return {"status":"FAILED", "message":"未启用审批或当前身份无权执行"}
        body = dict(action=action, id=identifier, tenant=who["tenant"], warehouse=who["warehouse"],
                    actor=who["sub"], role=who["role"], exp=min(int(time.time())+30,int(who["exp"])), **fields)
        payload = json.dumps(body, separators=(",", ":"))
        signature = hmac.digest(key,payload.encode(),"sha256").hex()
        try:
            async with asyncio.timeout(self.cfg.mcp.timeout), self.slots, session(self.cfg.mcp) as client:
                result = await client.call_tool(name, dict(payload=payload, signature=signature))
                data = result.structuredContent
                if not result.isError and data.get("id")==identifier and data.get("status") in {
                        "WAITING_APPROVAL","APPROVED","REJECTED","STALE","EXPIRED"}:
                    if action == "inspect":
                        return {k:data[k] for k in ("id","material","quantity","requester","status","expires")}
                    return {"status":data["status"],"workflowInstanceId":identifier}
        except Exception:
            pass
        return {"status":"FAILED","message":"无法确认提案状态，请按原编号核实，勿重复发起"}
