import uuid
import re
from .state.focus import FocusMemory
from wms_agent.security.context import scoped, principal
from .advice import advice_command
from .operations import operations_command
from typing import Any
from wms_agent.apps.warehouse.models.request_context import RequestContext


def knowledge_question(message):
    text = message.strip()
    explicit = re.match(r"^(?:/rag\s+|(?:知识库问答|查知识库|知识库)[：:\s]+)(.+)$", text, re.S)
    if explicit:
        return explicit[1].strip()
    # Keep live order diagnostics and operational follow-ups on their existing routes.
    if re.search(r"缺口|如果释放|模拟释放|假设释放|释放后|未完成|为什么|为何|原因|库存健康|经营诊断|根因分析|怎么补货|如何补货|哪些订单|执行情况|调拨建议|补货建议|结合制度|结合规程", text):
        return None
    if re.search(r"流程|步骤|操作规程|操作指南|操作手册|管理办法|作业规范|制度规定|注意事项|办理条件|需要哪些材料", text):
        return text
    if re.search(r"如何|怎样|怎么|咋样|请教|请问.{0,30}规定", text) and re.search(
            r"办理|操作|申请|审批|领取|领款|现金|现钞|入库|出库|盘点|调拨|上架|拣货|冻结|解冻|预占|移库", text):
        return text
    if re.search(r"(?:规则|制度|规程|操作方法|的操作)(?:是什么|有哪些|是怎样的)?[？?。]?$", text):
        return text
    return None


class AgentService:

    def __init__(
        self,
        agent_graph: Any,
        advice_reader=None,
        advice_scope=None,
    ):
        self.documents = None
        self.records = None
        self.devices = None
        self.planner = None
        self.rag = None
        self.capabilities = None
        self.tool_bindings = None
        self.health_focus = FocusMemory()
        self.investigation = None
        self.advice_reader = advice_reader
        self.advice_scope = advice_scope
        self.agent_graph = (
            agent_graph
        )

    async def chat(
        self,
        conversation_id: str,
        message: str,
        *,
        request_id: str | None = None,
        request_context: RequestContext | None = None,
    ) -> dict:

        if not conversation_id.strip():
            raise ValueError(
                "conversation_id不能为空"
            )

        if not message.strip():
            raise ValueError(
                "message不能为空"
            )

        request_id = request_id or str(
            uuid.uuid4()
        )

        if request_context is not None and request_context.conversation_id != conversation_id:
            raise ValueError("请求上下文不属于当前会话")

        who = principal.get()
        scope = (who["tenant"], who["warehouse"]) if who else self.advice_scope
        focus_key = (scoped(conversation_id), scope, request_context.user_id if request_context else None)
        from .nodes.agent.intent_recognition import rule_intent
        if who and request_context and (request_context.tenant_id, request_context.warehouse_id,
                                        request_context.user_id) != (*scope, who["sub"]):
            return dict(intent="UNKNOWN", status="CLARIFICATION_REQUIRED", answer="当前身份或仓库已变化，请重新登录。")
        # 仅对明确的代词追问复用物料。原始记录通过当前身份重新查询。
        from .inventory_records import TOPICS
        follow = re.fullmatch(r"(?:那|再查)?(?:它|这个物料)的?(.+?)(?:呢)?[？?。]?", message.strip())
        if follow and follow[1] in TOPICS:
            focus = self.health_focus.get(focus_key)
            if not focus or not focus.material:
                return dict(intent="INVENTORY_RECORDS", status="CLARIFICATION_REQUIRED", answer="请指定物料编码。")
            message = f"{focus.material} {follow[1]}"
        from .devices import device_question
        from .planning import compound
        from .planning.routing import requires_interpretation
        from .planning.conditional import conditional
        if (conditional(message) or compound(message) or device_question(message) or requires_interpretation(message)) and not message.strip().startswith(("/rag ", "知识库：", "查知识库：", "知识库问答")):
            self.health_focus.forget(focus_key)
            return await self._graph_chat(conversation_id, message, request_id, request_context, focus_key)
        question = knowledge_question(message) if self.rag else None
        if self.documents and who and request_context and not question:
            if rule_intent(message) is not None:
                self.health_focus.forget(focus_key)
                return await self._graph_chat(conversation_id, message, request_id, request_context, focus_key)
            from .order_inquiry import dispatch, HOLD
            previous = self.health_focus.get(focus_key)
            code = previous.material if previous else ""
            text = message.strip()
            if re.search("假设释放|如果释放|模拟释放|释放后",text) and "预占" in text and re.search("今日|今天",text):
                from .order_inquiry import MATERIAL
                codes=MATERIAL.findall(text)
                target=codes[0] if len(codes)==1 else code if not codes and previous and previous.topic=="holds" else ""
                if not target or len(re.findall(r"[a-zA-Z][a-zA-Z0-9_-]*",text))!=len(codes) or re.search("跨仓|所有仓|全公司|昨天|指定订单",text):
                    return dict(intent="DOCUMENT_ANALYSIS",status="CLARIFICATION_REQUIRED",answer="请指定当前仓一个物料，例如模拟释放 MAT002 超期预占对今天出库的影响。")
                text=target+" 超期预占明细模拟测算"
            if re.fullmatch(r"(?:那|其中|这些)?(?:哪些|有多少|多少)(?:订单|预占|单)?(?:已经|已)?(?:超期|逾期)(?:了)?[？?。]?", text):
                if not code or previous.topic != "holds":
                    return dict(intent="DOCUMENT_ANALYSIS", status="CLARIFICATION_REQUIRED",
                                answer="请指定查询范围，例如 MAT002 的超期预占。")
                text = code + " 超期预占明细"
            if code and previous.topic == "holds" and re.fullmatch(r"(?:那|这|这些)?(?:按|按照|根据)(?:公司)?制度(?:能|可以|允许)释放吗[？?。]?", text):
                text = code + " 预占明细结合制度是否允许释放"
            doc = await dispatch(text, self.documents, scope[1], code, self.rag)
            if doc:
                result, material = doc
                self.health_focus.forget(focus_key)
                if material and result["status"]!="FAILED":
                    kind = "holds" if HOLD.search(text) or result.get("includes_holds") else "document"
                    self.health_focus.remember(focus_key, material, kind)
                return result
        trace = re.fullmatch(r"(?:异常调查|调查异常|库存追溯|根因分析)\s*([A-Za-z0-9_-]{1,64})[？?。]?", message.strip())
        if trace and who and who.get("_session") and self.advice_reader and request_context:
            from .trace_material import trace_material
            self.health_focus.forget(focus_key)
            return await trace_material(trace[1], self.advice_reader, request_context, scope, self.rag)
        if question:
            self.health_focus.forget(focus_key)
            try:
                answer = await self.rag.answer(question)
                return dict(status="SUCCESS", intent="knowledge", answer=answer)
            except Exception:
                return dict(status="FAILED", intent="knowledge", answer="知识检索失败，请检查授权、问题长度和服务状态。")
        followup = re.fullmatch(r"(?:那|再|继续)?(?:看看)?(?:这个物料|它|这些物料)?(?:能否调拨|可以调拨吗|怎么补货|如何补货|能调拨吗|为什么会缺货|为什么会呆滞|到货推迟两天呢|方案对比)[？?。]?", message.strip())
        if followup:
            previous = self.health_focus.get(focus_key)
            if not previous:
                return dict(intent="INVENTORY_HEALTH", status="CLARIFICATION_REQUIRED",
                            answer="请先指定物料或查询当前仓库的库存健康。")
            topic = "经营诊断" if re.search("为什么|到货推迟|方案对比", message) else "跨仓调拨建议"
            message = topic + " " + previous.material
        health = await operations_command(message, self.advice_reader, request_context, scope)
        if health is not None:
            if request_context and "health" in health:
                rows = health["health"]["rows"]
                self.health_focus.remember(focus_key, rows[0]["code"] if len(rows) == 1 else "", "health")
            else:
                self.health_focus.forget(focus_key)
            if "health" in health and re.search("制度|规程", message):
                try:
                    hits = await self.rag.search(message, kind="answer") if self.rag else []
                except Exception:
                    hits = []
                if hits:
                    health["answer"] += "\n\n授权制度原文\n" + "\n".join(
                        f"[{h['source']}] {h['text']}" for h in hits)
                else:
                    health["status"] = "PARTIAL"
                    health["answer"] += "\n未取得相关的授权制度，以上仅为库存测算。"
            return health
        self.health_focus.forget(focus_key)
        if self.investigation:
            report = await self.investigation.run(message,request_context,self.advice_reader,scope)
            if report is not None:
                return report
        advice = await advice_command(message, self.advice_reader, request_context, scope)
        if advice is not None:
            return advice

        return await self._graph_chat(conversation_id, message, request_id, request_context, focus_key)

    async def _graph_chat(self, conversation_id, message, request_id, request_context, focus_key):
        who = principal.get()
        initial_state = {
            # 可信身份与分析结果只能属于当前请求，不能继承旧检查点。
            "request_context": (
                {**request_context.model_dump(mode="json", by_alias=True), "requestId": request_id}
                if request_context is not None else None
            ),
            "error_code": None,
            "error_message": None,
            "analysis_request": None,
            "analysis_result": None,
            "analysis_evidence": [],
            "conversation_id":
                conversation_id,

            "request_id":
                request_id,

            "user_message":
                message.strip(),

            # 每一轮请求都重新决定是否创建业务流程。
            # 不能从会话 Checkpoint 继承上一次已经结束或等待审批的实例。
            "workflow_instance_id":
                None,

            "active_workflow":
                None,
        }

        config = {
            "configurable": {
                # LangGraph仍然要求字段名thread_id
                # 但这里它的业务语义已经是conversation_id
                "thread_id": scoped(conversation_id),
            }
        }

        from .read_intent import ReadAccess, READ_INTENTS
        access = ReadAccess(self.documents, self.rag, self.records, self.devices, self.investigation,
                            self.planner, self.tool_bindings() if self.tool_bindings else {}) if who and request_context else None
        reply = await self.agent_graph.ainvoke(initial_state, config=config, context=access)
        if self.documents and who and request_context and isinstance(reply,dict) and reply.get("status")=="SUCCESS":
            from .order_inquiry import MATERIAL
            codes = MATERIAL.findall(message)
            if len(codes) == 1:
                if reply.get("turn_intent") == "HOLD_DETAILS" and reply.get("material_code") == codes[0]:
                    self.health_focus.remember(focus_key, codes[0], "holds")
                elif (reply.get("turn_intent") == "INVENTORY_RECORDS"
                      or ("库存" in message and reply.get("turn_intent") not in READ_INTENTS)):
                    self.health_focus.remember(focus_key, codes[0], "inventory")
        return reply

    async def get_checkpoint_state(self, thread_id: str) -> dict:
        """将快照转换为 HTTP 可序列化的调试数据。"""
        snapshot = await self.agent_graph.aget_state({"configurable": {"thread_id": scoped(thread_id)}})
        return {"threadId": thread_id, "values": snapshot.values,
                "next": list(snapshot.next), "createdAt": snapshot.created_at}

    async def get_checkpoint_history(self, thread_id: str) -> list[dict]:
        """限制单次读取数量，避免历史无限增长导致响应过大。"""
        return [{"values": snapshot.values, "next": list(snapshot.next),
                 "createdAt": snapshot.created_at}
                async for snapshot in self.agent_graph.aget_state_history(
                    {"configurable": {"thread_id": scoped(thread_id)}}, limit=100)]
