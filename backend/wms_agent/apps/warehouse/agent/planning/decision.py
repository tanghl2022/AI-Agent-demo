"""从模型方法键或已绑定目标生成可执行的只读决策。"""
from dataclasses import dataclass
from enum import StrEnum
from wms_agent.config import PLANNING


class Action(StrEnum):
    READ = "read"
    VERIFY = "verify"
    FINISH = "stop"
    REJECT = "reject"


@dataclass(frozen=True)
class Decision:
    action: Action
    keys: tuple[str, ...] = ()
    reason: str = ""


def decide(selected, bindings, state):
    """控制动作与读取互斥。只接受本轮绑定，按实际动作去重，不截断超限计划。"""
    if not selected:
        return Decision(Action.REJECT, reason="预算不足或复核计划无效")
    if list(selected) == [Action.FINISH]:
        return Decision(Action.FINISH, reason="模型选择停止")
    if list(selected) == [Action.VERIFY]:
        return Decision(Action.VERIFY, reason="核验已有证据")
    if any(key in (Action.FINISH, Action.VERIFY) or key not in bindings for key in selected):
        return Decision(Action.REJECT, reason="复核动作未绑定或相互冲突")
    keys = tuple(dict.fromkeys(bindings[key] for key in selected))
    attempted = set(state.get("tasks", ())).union(state.get("results", {}))
    if attempted.intersection(keys) or len(keys) + len(attempted) > PLANNING.max_tasks:
        return Decision(Action.REJECT, reason="已尝试该动作或任务预算不足")
    return Decision(Action.READ, keys)
