"""装配复合查询的 LangGraph 节点和边。"""
from langgraph.graph import StateGraph, START, END
from ...workflows.cross_domain_diagnosis.graph import build_diagnosis
from .contracts import Work, VCS
from .planner import plan
from .synthesis import verify, compose
from .collection import collect
from .conditional import reconsider
from .replanning import fill_gaps, reconsider_evidence


def dispatch(state: Work):
    tasks = set(state["tasks"])
    if state["analysis"] and "warehouse" in tasks and VCS.intersection(tasks):
        return "cross_domain_diagnosis"
    return "collect"


def build():
    graph = StateGraph(Work)
    for node in (plan, collect, reconsider, fill_gaps, reconsider_evidence, verify, compose):
        graph.add_node(node.__name__, node)
    graph.add_edge(START,"plan")
    graph.add_node("cross_domain_diagnosis", build_diagnosis(Work, collect, verify))
    graph.add_conditional_edges("plan", dispatch, ["collect", "cross_domain_diagnosis"])
    graph.add_edge("cross_domain_diagnosis", "compose")
    graph.add_conditional_edges("collect", lambda s: "reconsider" if s.get("deferred") else "fill_gaps",
                                ["reconsider", "fill_gaps"])
    graph.add_edge("fill_gaps", "reconsider_evidence")
    graph.add_conditional_edges("reconsider_evidence",
                                lambda state: "reconsider_evidence" if state.get("review_progress") else "verify",
                                ["reconsider_evidence", "verify"])
    graph.add_edge("reconsider", "verify")
    graph.add_edge("verify","compose")
    graph.add_edge("compose",END)
    return graph.compile(checkpointer=False)


workflow = build()
