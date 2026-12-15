import uuid
from wms_agent.identity import scoped, principal
from .advice import advice_command
from .health import health_command
from typing import Any
from wms_agent.apps.warehouse.models.request_context import RequestContext


class AgentService:

    def __init__(
        self,
        agent_graph: Any,
        advice_reader=None,
        advice_scope=None,
    ):
        self.rag = None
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
        if self.rag and message.startswith(("/rag ", "知识库问答 ", "查知识库 ")):
            try:
                answer = await self.rag.answer(message.split(" ", 1)[1].strip())
                return dict(status="SUCCESS", intent="knowledge", answer=answer)
            except Exception:
                return dict(status="FAILED", intent="knowledge", answer="知识检索失败，请检查授权、问题长度和服务状态。")
        health = await health_command(message, self.advice_reader, request_context, scope)
        if health is not None:
            return health
        if self.investigation:
            report = await self.investigation.run(message,request_context,self.advice_reader,scope)
            if report is not None:
                return report
        advice = await advice_command(message, self.advice_reader, request_context, scope)
        if advice is not None:
            return advice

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

        return (
            await self.agent_graph.ainvoke(
                initial_state,
                config=config,
            )
        )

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
