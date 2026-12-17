"""装配复合查询的 LangGraph 节点和边。"""
from langgraph.graph import StateGraph, START, END
from ...workflows.cross_domain_diagnosis.graph import build_diagnosis
from .contracts import Work, VCS
from .planner import plan
from .synthesis import verify, compose
from .collection import collect


def dispatch(state: Work):
    tasks = set(state["tasks"])
    if state["analysis"] and "warehouse" in tasks and VCS.intersection(tasks):
        return "cross_domain_diagnosis"
    return "collect"


def build():
    graph = StateGraph(Work)
    for node in (plan, collect, verify, compose):
        graph.add_node(node.__name__, node)
    graph.add_edge(START,"plan")
    graph.add_node("cross_domain_diagnosis", build_diagnosis(Work, collect, verify))
    graph.add_conditional_edges("plan", dispatch, ["collect", "cross_domain_diagnosis"])
    graph.add_edge("cross_domain_diagnosis", "compose")
    graph.add_edge("collect","verify")
    graph.add_edge("verify","compose")
    graph.add_edge("compose",END)
    return graph.compile(checkpointer=False)


workflow = build()
