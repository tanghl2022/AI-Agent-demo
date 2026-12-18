"""Read-only specialist orchestration. Evidence never becomes an instruction."""
import asyncio
from collections import OrderedDict
import re
from time import monotonic
from wms_agent.security.context import principal
from .advice import advice_command
from .events.event_context import get_event_publisher
from .events.event_types import AgentEventType


async def specialist(name, task):
    publisher = get_event_publisher()
    if publisher:
        await publisher.publish(AgentEventType.TOOL_START, node="investigation", status="RUNNING",
                                data={"toolName":name})
    success = False
    try:
        answer = await asyncio.wait_for(task,18)
        success = True
        return answer
    finally:
        if publisher:
            await publisher.publish(AgentEventType.TOOL_END, node="investigation",
                status="SUCCESS" if success else "FAILED",
                data={"toolName":name,"success":success,"summary":name+("已取得证据" if success else "未取得有效证据")})


class Investigation:
    def __init__(self, index, inventory):
        self.index = index
        self.inventory = inventory
        self.preferences = OrderedDict()

    async def stock(self, code):
        return (await self.stock_observation(code))["answer"]

    async def stock_observation(self, code):
        """复用同一次权威读取，预占标记仅在本轮本地判断是否值得继续核查。"""
        result = await self.inventory.query_stock(code)
        if result.material_code != code or any(type(q) is not int for q in (
                result.total_qty, result.reserved_qty, result.frozen_qty, result.available_qty)):
            raise ValueError("库存证据不完整")
        answer = (f"[WMS {code}] 总库存 {result.total_qty}，预占 {result.reserved_qty}，"
                  f"冻结 {result.frozen_qty}，可用 {result.available_qty}。")
        return dict(status="SUCCESS", answer=answer, active_hold=result.reserved_qty > 0,
                    frozen=result.frozen_qty > 0)

    async def locations(self, code):
        result = await self.inventory.query_locations(code)
        if result.material_code != code or not result.locations:
            raise ValueError()
        values = [f"{x.location_code}（{x.quantity if x.quantity is not None else '数量未知'}）"
                  for x in result.locations[:8]]
        more = "，仅列前 8 项" if len(result.locations)>8 else ""
        return "[WMS 库位] "+ "、".join(values)+more

    async def knowledge(self, scope, query, limit):
        docs = await asyncio.to_thread(self.index.search, scope, query, limit)
        if not docs:
            raise LookupError()
        return "\n".join(f"{d.citation} 原文摘录：{d.text}" for d in docs)

    async def run(self, text, context, reader, allowed_scope):
        text = text.strip()
        natural = re.fullmatch(r"(?:请)?(?:综合调查|联合排查)\s*([A-Za-z0-9_-]+)\s*(.+)?",text)
        if natural:
            text = f"/investigate {natural[1]} {natural[2] or '冻结'}"
        if text.startswith("查制度 "):
            text = "/kb "+text[4:]
        command,*args = text.split()
        if command not in {"/kb","/investigate","/memory"}:
            return None
        def reply(status, answer):
            return dict(status=status,answer=answer,intent=command[1:].upper())
        if not context or not context.warehouse_id:
            return reply("FAILED","请使用已认证的仓库会话。")
        role = (principal.get() or {}).get("role","reader")
        scope = (context.tenant_id,context.warehouse_id,role)
        key = (*scope,context.user_id,context.conversation_id)
        if command=="/memory":
            if args not in (["简洁"],["详细"],["清除"]):
                return reply("CLARIFICATION_REQUIRED","可选 /memory 简洁、详细、清除。")
            self.preferences.pop(key,None)
            if args!=["清除"]:
                self.preferences[key] = (args[0],monotonic()+1800)
                if len(self.preferences)>500:
                    self.preferences.popitem(last=False)
            return reply("SUCCESS","当前会话的制度摘录偏好已更新。")
        style, expiry = self.preferences.get(key,("",0))
        limit = 1 if expiry>monotonic() and style=="简洁" else 3
        if not args or len(text)>200:
            return reply("CLARIFICATION_REQUIRED","请提供简短的制度关键词或调查物料。")
        if command=="/kb":
            try:
                return reply("SUCCESS",await specialist("制度",self.knowledge(scope," ".join(args),limit)))
            except LookupError:
                return reply("FAILED","未检索到可引用的授权制度。")
        code = args[0]
        if not re.fullmatch("[A-Za-z0-9_-]{1,64}",code):
            return reply("CLARIFICATION_REQUIRED","请提供有效物料编码。")
        query = " ".join(args[1:]) or "冻结"
        tasks = {"库存":self.stock(code),"库位":self.locations(code),
                 "制度":self.knowledge(scope,query,limit)}
        if "补货" in query or "采购" in query:
            async def supply():
                plan = await advice_command("/replenish "+code,reader,context,allowed_scope)
                if plan["status"]!="SUCCESS":
                    raise ValueError()
                return plan["answer"]
            tasks["补货"] = supply()
        results = await asyncio.gather(*(specialist(k,v) for k,v in tasks.items()),
                                       return_exceptions=True)
        valid = sum(isinstance(v,str) for v in results)
        lines = [v if isinstance(v,str) else f"{k}未取得有效证据。" for k,v in zip(tasks,results)]
        status = "SUCCESS" if valid==len(tasks) else "PARTIAL" if valid else "FAILED"
        return reply(status,"\n".join(lines))
