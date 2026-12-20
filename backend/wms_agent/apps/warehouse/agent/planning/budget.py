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


def call_limit(state=None):
    """只有上一轮补查确实推进、当前计量完整时才逐轮释放额外额度。"""
    meter = current.get()
    limit = PLANNING.max_model_calls
    if (state and not state.get("recovery_pending") and state.get("review_progress") and state.get("draft", {}).get("analysis")
            and meter and not meter.get("missing") and meter.get("calls", 0) > 0
            and meter.get("input", 0) > 0 and meter.get("output", 0) > 0):
        successful = state.get("runtime_rounds", 0) - int(bool(state.get("recovery_used")))
        limit += min(PLANNING.extra_review_calls, max(0, successful))
    return limit


def within_budget(reserve=0, *, review=None):
    meter = current.get() or {}
    # A soft stop before each call, never estimate missing provider usage as zero.
    return not (meter.get("missing") or meter.get("calls",0) + reserve >= call_limit(review)
            or meter.get("input",0) + meter.get("output",0) >= PLANNING.max_known_tokens)


def review_capacity(state):
    """复核共用整轮任务、模型、时限和 Token 预算。无计量器时按已完成复核计数。"""
    if remaining(state) < PLANNING.inference_seconds or not within_budget(review=state):
        return 0
    used = max(state.get("runtime_rounds", 0), (current.get() or {}).get("calls", 0))
    return max(0, min(PLANNING.max_tasks - len(state["tasks"]), call_limit(state) - used))
