"""跨域诊断子图。只传递已授权的读取器，复用主图的并发取证和模型预算。"""
import asyncio
from wms_agent.config import PLANNING
from ...models.diagnosis import OUTBOUND, FollowUp

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from wms_agent.security.context import principal
from ...subagents.warehouse_operation.agent import WarehouseOperationSubAgent


def assess(state):
    results = state["results"]
    evidence = [r["evidence"] for r in results.values() if r.get("evidence")]
    warehouse = next((e for e in evidence if e["source"] == "WMS"), None)
    device = next((e for e in evidence if e["source"] == "VCS-DEMO"), None)
    flags = warehouse["flags"] if warehouse else []
    outbound = bool(OUTBOUND.search(state["text"]))
    findings, allowed = WarehouseOperationSubAgent.propose(flags, outbound)
    if not warehouse:
        findings.append("未取得当前仓运营证据，不能判断业务侧瓶颈。")
    if not device:
        findings.append("设备侧未取得有效演练数据。")
    elif "blocked" in device["flags"] and outbound:
        findings.append("演练出口出现阻塞，可作为排查方向，不能据此认定实际出库受阻。")
    elif "unavailable" in device["flags"]:
        findings.append("部分设备观测不完整，不能按正常运行处理。")

    # 仅在今日确有出库且未查过明细时允许收窄范围。禁止用演练告警触发业务扩查。
    if len(results) >= PLANNING.max_tasks or {"stock", "locations", "holds", "shipments"}.intersection(results):
        allowed = []
    return {"diagnosis": {"findings": findings, "allowed": allowed}}


def next_step(state):
    if state.get("follow_up") in state["diagnosis"]["allowed"]:
        return "investigate"
    return END


async def investigate(state, runtime: Runtime):
    who = principal.get()
    specialist = WarehouseOperationSubAgent(runtime.context.documents, who["warehouse"],
                                            tuple(who.get("permissions", ())))
    try:
        result = await asyncio.wait_for(specialist.investigate(state["follow_up"]), timeout=PLANNING.task_seconds)
    except Exception:
        result = dict(status="FAILED", answer="未取得今日未完成出库明细，不能视为没有积压。")
    return {"results": {**state["results"], FollowUp.OPEN_OUTBOUND: result}}


def build_diagnosis(state_type, collect, verify):
    graph = StateGraph(state_type)
    graph.add_node("dispatch", collect)
    graph.add_node("assess", assess)
    graph.add_node("decide", verify)
    graph.add_node("investigate", investigate)
    graph.add_edge(START, "dispatch")
    graph.add_edge("dispatch", "assess")
    graph.add_edge("assess", "decide")
    graph.add_conditional_edges("decide", next_step, ["investigate", END])
    graph.add_edge("investigate", END)
    return graph.compile(checkpointer=False)
