"""Only request-scoped readers cross the graph boundary, never checkpointed clients."""
from dataclasses import dataclass, field
import re
from typing import Any

from langgraph.runtime import Runtime
from wms_agent.security.context import principal
from .devices import device_question
from ..subagents.device_analysis.agent import DeviceAnalysisSubAgent
from ..subagents.warehouse_operation.agent import WarehouseOperationSubAgent
from .inventory_records import answer_records
from .daily import supported_scope
from .documents import WRITE, analyze
from .order_inquiry import MATERIAL

DOCUMENTS = {
    "HOLD_DETAILS": "预占明细",
    "SHIPMENT_OPEN": "出库订单未完成",
    "RECEIPT_OPEN": "入库订单未完成",
}
READ_INTENTS = frozenset({"COMPOUND_READ", "VCS_DEMO", "INVENTORY_RECORDS", "DAILY_OVERVIEW", "KNOWLEDGE", *DOCUMENTS})


@dataclass(frozen=True)
class ReadAccess:
    documents: Any
    rag: Any
    records: Any = None
    devices: Any = None
    investigation: Any = None
    planner: Any = None
    bindings: dict = field(default_factory=dict)
    skill_snapshot: Any = None


async def read_intent(state: dict, runtime: Runtime[ReadAccess]) -> dict:
    access = runtime.context
    who = principal.get()
    text = state["user_message"]
    intent = state["intent"]
    # Don't retain inferred parameters for later follow-ups.
    reset = dict(material_code=None, quantity=None, location_code=None)

    def clarify(answer):
        return dict(**reset, status="CLARIFICATION_REQUIRED", answer=answer)

    if not access or not who or not state.get("request_context"):
        return clarify("请登录并选择当前仓库。")
    if intent == "COMPOUND_READ":
        from .planning import compound, workflow
        goal = None
        from .state.goal import material_objectives, DEMAND
        objectives = material_objectives(text)
        if objectives and DEMAND.search(text):
            return clarify("请说明需要多少件物料，才能核对可用量是否足够及取货位置。")
        pair = state.get("turn_material_pair", False)
        targets = state.get("turn_targets", [])
        from .planning.conditional import conditional
        if conditional(text) and not targets:
            return clarify("请说明先查什么、满足什么条件再补查。")
        if not compound(text) and not pair and not targets:
            goal = state.get("turn_diagnosis_goal")
            if not goal:
                return clarify("未能确认全部查询目标，请分别说明要查的单据、物料或设备。")
        import asyncio
        from wms_agent.config import PLANNING
        try:
            async with asyncio.timeout(PLANNING.runtime_seconds):
                result = await workflow.ainvoke({"text": text, "semantic_goal": goal, "material_pair": pair, "targets": targets, "objectives": objectives, "draft": state.get("turn_draft", {})}, context=access)
        except TimeoutError:
            return dict(**reset,status="FAILED",answer="复合查询达到运行时限，请缩小查询范围。")
        return dict(**reset, status=result["status"], answer=result["answer"])
    if intent == "VCS_DEMO":
        if not device_question(text):
            return clarify("请说明需要查看的演练设备。")
        result = await DeviceAnalysisSubAgent(access.devices).analyze(text)
        result.pop("evidence", None)
        return {**reset, **result}
    if intent == "INVENTORY_RECORDS":
        if not who.get("_session") or not access.records:
            return clarify("请使用已授权的仓库会话查询库存记录。")
        return {**reset, **await answer_records(text, access.records, who["warehouse"])}
    if intent == "KNOWLEDGE":
        if not access.rag:
            return clarify("当前未启用知识检索。")
        try:
            return dict(**reset, intent="knowledge", status="SUCCESS", answer=await access.rag.answer(text))
        except Exception:
            return dict(**reset, intent="knowledge", status="FAILED", answer="授权知识检索失败，请稍后重试。")
    if not access.documents:
        return clarify("当前未启用单据查询。")
    if intent == "DAILY_OVERVIEW":
        if not supported_scope(text) or WRITE.search(text):
            return clarify("概览仅支持当前仓今日运行情况。请单独说明查询范围或业务问题。")
        specialist = WarehouseOperationSubAgent(access.documents, who["warehouse"], tuple(who.get("permissions", ())))
        result = await specialist.analyze()
        result.pop("evidence", None)
        return {**reset, **result}
    if WRITE.search(text) or re.search(
            "释放|冻结|过账|扣减|执行|跨仓|各仓|全部仓|明天|昨日|本月|上月|其他仓|多仓|每个仓|上季度|去年|前天|最近", text):
        return clarify("请指定当前仓的只读单据查询范围，助手不办理业务操作。")
    codes = MATERIAL.findall(text)
    if intent == "HOLD_DETAILS" and len(codes) != 1:
        return clarify("请指定需要核查预占的物料编码。")
    query = text.replace("当天", "今天").replace("本日", "今天")
    result, material = await analyze(query + " " + DOCUMENTS[intent], access.documents, who["warehouse"])
    return {**reset, **result, "material_code": material or None}
