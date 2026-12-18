"""只读运行预算。超时与缺失用量均不能成为重试理由。"""
from time import monotonic
from wms_agent.config import PLANNING
from wms_agent.observability.context import current


def remaining(state):
    deadline = state.get("deadline")
    return PLANNING.task_seconds if deadline is None else max(0,min(PLANNING.task_seconds, deadline-monotonic()))


def pending(state):
    """只执行本轮尚未尝试的键，禁止重复失败重试和超限截断。"""
    prior = state.get("results", {})
    tasks = [key for key in dict.fromkeys(state["tasks"]) if key not in prior]
    if len(tasks) + len(prior) > PLANNING.max_tasks:
        raise ValueError("超出执行预算")
    return tasks


def within_budget(reserve=0):
    meter = current.get() or {}
    # A soft stop before each call, never estimate missing provider usage as zero.
    return not (meter.get("missing") or meter.get("calls",0) + reserve >= PLANNING.max_model_calls
            or meter.get("input",0) + meter.get("output",0) >= PLANNING.max_known_tokens)
