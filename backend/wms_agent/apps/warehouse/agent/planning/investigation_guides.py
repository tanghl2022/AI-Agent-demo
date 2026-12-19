"""按本次证据构建只读调查指引，不能从提示词或外部工具说明取得执行权限。"""
from dataclasses import dataclass
from ...models.diagnosis import FOLLOW_UP_READS, FollowUp, TODAY_RECEIPTS
from ..capabilities.descriptor import DIRECTORY, MATERIAL_VIEWS
from ..order_inquiry import MATERIAL
from .routing import TODAY, WAREHOUSE, omitted, warehouse_anchor
from .conditional import SIGNALS


@dataclass(frozen=True)
class Guide:
    """模型只接收有限状态、业务方法及本轮允许的候选。"""
    facts: dict
    options: dict


def material_guide(observed, catalog, *, autonomous=False):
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
    if autonomous:
        # 主动调查允许从完整的同物料证据继续选读，调查信号不再限定读取顺序。
        for key, item in observed.items():
            if item.complete and (key in MATERIAL_VIEWS or (item.material_bound and item.states)):
                facts.setdefault(key, item.states or item.status)
        if facts:
            options.update({key: label for key, label in catalog.items()
                            if key in MATERIAL_VIEWS and key not in observed})
    # 无当前预占已排除这条调查路径，不能靠旧缺货信号反向重开。
    for source, related in (("stock", "holds"), ("holds", "stock")):
        item = observed.get(source)
        if item and item.complete and item.active_hold is False:
            options.pop(related, None)
    return Guide(facts, options)


def anomaly_only(state):
    """模型识别的异常前提只能收窄复核范围，不能解除已识别的条件。"""
    from .conditional import conditional
    return conditional(state["text"]) or bool(state.get("draft", {}).get("anomaly_condition"))


def operations_guide(state, catalog):
    """未限定物料的当日调查。全仓信号只授权核查相应方向，不推出具体物料。"""
    results = state["results"]
    first = results.get("warehouse", {})
    text = state["text"]
    if (not state.get("draft", {}).get("analysis") or not TODAY.search(text)
            or not (WAREHOUSE.search(text) or warehouse_anchor(state)) or first.get("status") != "SUCCESS"):
        return None
    evidence = first.get("evidence", {})
    if evidence.get("source") != "WMS":
        return None
    flags = set(evidence.get("flags", ()))
    facts, options = {}, {}
    gated = anomaly_only(state)
    for action, spec in FOLLOW_UP_READS.items():
        if spec.kind not in catalog or spec.kind in results:
            continue
        outbound = action == FollowUp.OPEN_OUTBOUND
        activity = spec.evidence in flags or (not outbound and TODAY_RECEIPTS in flags)
        risk = "today_shortage" in flags if outbound else spec.evidence in flags
        if not activity or (gated and not risk):
            continue
        # 有收发活动只说明可以核对完成情况，不能据此宣称已经发生异常。
        facts[spec.direction] = (f"今日有{spec.direction}记录，未确认异常" if not risk else
                                 SIGNALS["today_shortage"] if outbound else
                                 "今日有收货且存在未结入库，未结可能含历史记录")
        if action not in results:
            options[action.value] = spec.label
        elif results[action]["status"] == "SUCCESS" and type(results[action].get("backlog")) is bool:
            facts[spec.label] = results[action]["backlog"]
    return Guide(facts, options)


def guide_for(state, observed, catalog):
    """不同范围须各自绑定。显式条件由独立分支执行，复核不得重开未满足的条件。"""
    codes = set(MATERIAL.findall(state["text"]))
    from .routing import restrict_review
    if len(codes) > 1 or state.get("trigger") or state.get("deferred"):
        return None
    blocked = omitted(state)
    catalog = {key: label for key, label in catalog.items() if key not in blocked}
    if not codes:
        guide = operations_guide(state, catalog)
    else:
        # “发现异常再追查”不能仅因成功读到空结果就扩展查询。
        signal = any(item.complete and (item.triggers or item.frozen) for item in observed.values())
        investigate = state.get("draft", {}).get("analysis")
        autonomous = bool(investigate and (not anomaly_only(state) or signal))
        guide = material_guide(observed, catalog, autonomous=autonomous)
        # 只有用户另行明确指定的全仓目标才能与物料调查并行。不得从物料自行扩到全仓。
        if investigate and warehouse_anchor(state):
            operations = operations_guide(state, catalog)
            if operations:
                guide = Guide({**guide.facts, **operations.facts}, {**guide.options, **operations.options})
    return Guide(guide.facts, restrict_review(state["text"], guide.options)) if guide else None
