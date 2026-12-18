"""按本次证据构建只读调查指引，不能从提示词或外部工具说明取得执行权限。"""
from dataclasses import dataclass
from ...models.diagnosis import FOLLOW_UP_READS, FollowUp
from ..capabilities.descriptor import DIRECTORY
from ..order_inquiry import MATERIAL
from .routing import TODAY, WAREHOUSE
from .conditional import SIGNALS


@dataclass(frozen=True)
class Guide:
    """模型只接收有限状态、业务方法及本轮允许的候选。"""
    facts: dict
    options: dict


def material_guide(observed, catalog):
    facts = {key: item.states or item.status for key, item in observed.items() if item.triggers}
    # 负证据可推进已有调查，但绝不独立开放一个动作。
    for key in ("stock", "holds"):
        item = observed.get(key)
        if item and item.complete:
            verified = {name: value for name, value in (("预占", item.active_hold), ("冻结", item.frozen))
                        if value is not None}
            if verified:
                facts[key] = verified
    states = set().union(*(item.triggers for item in observed.values()))
    options = {key: label for key, label in catalog.items() if key not in observed and key in DIRECTORY
               and states.intersection(DIRECTORY[key].investigates)}
    # 无当前预占已排除这条调查路径，不能靠旧缺货信号反向重开。
    for source, related in (("stock", "holds"), ("holds", "stock")):
        item = observed.get(source)
        if item and item.complete and item.active_hold is False:
            options.pop(related, None)
    return Guide(facts, options)


def operations_guide(state, catalog):
    """未限定物料的当日调查。全仓信号只授权核查相应方向，不推出具体物料。"""
    results = state["results"]
    first = results.get("warehouse", {})
    text = state["text"]
    if (not state.get("draft", {}).get("analysis") or not TODAY.search(text)
            or not WAREHOUSE.search(text) or first.get("status") != "SUCCESS"):
        return None
    evidence = first.get("evidence", {})
    if evidence.get("source") != "WMS":
        return None
    flags = set(evidence.get("flags", ()))
    facts, options = {}, {}
    for action, spec in FOLLOW_UP_READS.items():
        if spec.evidence not in flags or spec.kind not in catalog or spec.kind in results:
            continue
        if action == FollowUp.OPEN_OUTBOUND and "today_shortage" not in flags:
            continue
        facts[spec.direction] = (SIGNALS["today_shortage"] if action == FollowUp.OPEN_OUTBOUND
                                 else "今日有收货且存在未结入库，未结可能含历史记录")
        if action not in results:
            options[action.value] = spec.label
        elif results[action]["status"] == "SUCCESS" and type(results[action].get("backlog")) is bool:
            facts[spec.label] = results[action]["backlog"]
    return Guide(facts, options)


def guide_for(state, observed, catalog):
    """已有单物料绑定时不得退回全仓调查。"""
    codes = set(MATERIAL.findall(state["text"]))
    if not codes:
        return operations_guide(state, catalog)
    return material_guide(observed, catalog) if len(codes) == 1 else None
