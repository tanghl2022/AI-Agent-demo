"""跨域诊断子图。只传递已授权的读取器，复用主图的并发取证和模型预算。"""
import asyncio
from wms_agent.config import PLANNING
from ...models.diagnosis import OUTBOUND, FOLLOW_UP_READS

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
    inbound = any(word in state["text"] for word in ("收货", "到货", "入库"))
    findings, allowed = WarehouseOperationSubAgent.propose(flags, outbound, inbound)
    if not warehouse:
        findings.append("未取得当前仓运营证据，不能判断业务侧瓶颈。")
    if not device:
        findings.append("设备侧未取得有效演练数据。")
    elif "blocked" in device["flags"] and outbound:
        findings.append("演练出口出现阻塞，可作为排查方向，不能据此认定实际出库受阻。")
    elif "unavailable" in device["flags"]:
        findings.append("部分设备观测不完整，不能按正常运行处理。")

    # 只有完整运营证据才能产生动作。已有同方向明细或物料约束时不得扩大范围。
    allowed = [action for action in allowed if action not in results and FOLLOW_UP_READS[action].kind not in results]
    if (len(results) >= PLANNING.max_tasks or {"stock", "locations", "holds"}.intersection(results)
            or results.get("warehouse", {}).get("status") != "SUCCESS"):
        allowed = []
    return {"diagnosis": {"findings": findings, "allowed": allowed}}


def next_step(state):
    if state.get("follow_up") in state["diagnosis"]["allowed"]:
        return "investigate"
    return END


async def investigate(state, runtime: Runtime):
    action = state["follow_up"]
    if action not in assess(state)["diagnosis"]["allowed"]:
        return {}
    who = principal.get()
    specialist = WarehouseOperationSubAgent(runtime.context.documents, who["warehouse"],
                                            tuple(who.get("permissions", ())))
    try:
        result = await asyncio.wait_for(specialist.investigate(state["follow_up"]), timeout=PLANNING.task_seconds)
    except Exception:
        result = dict(status="FAILED", answer=f"未取得{FOLLOW_UP_READS[action].label}明细，不能视为没有积压。")
    return {"results": {**state["results"], action: result}}


def after_read(state):
    """只有本轮产生可验证的新证据且存在未查方向时，才允许再规划。"""
    result = state["results"].get(state["follow_up"], {})
    if (state.get("reassess") and result.get("status") == "SUCCESS"
            and type(result.get("backlog")) is bool and assess(state)["diagnosis"]["allowed"]):
        return "assess"
    return END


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
    graph.add_conditional_edges("investigate", after_read, ["assess", END])
    return graph.compile(checkpointer=False)
