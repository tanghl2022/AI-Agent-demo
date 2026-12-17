"""装配复合查询的 LangGraph 节点和边。"""
from langgraph.graph import StateGraph, START, END
from .contracts import Work
from .planner import plan
from .synthesis import verify, compose
from .collection import collect


def build():
    graph = StateGraph(Work)
    for node in (plan, collect, verify, compose):
        graph.add_node(node.__name__, node)
    graph.add_edge(START,"plan")
    graph.add_edge("plan","collect")
    graph.add_edge("collect","verify")
    graph.add_edge("verify","compose")
    graph.add_edge("compose",END)
    return graph.compile(checkpointer=False)


workflow = build()
