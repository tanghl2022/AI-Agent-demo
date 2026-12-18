"""只根据当前信号、查询范围和结果完整性描述缺口，不开放新动作。"""
from ...models.diagnosis import FOLLOW_UP_READS
from ..state.observation import observations
from .contracts import LABELS


def gaps(results, options=()):
    """明确区分可补查、已尝试但不可用和需要历史关联的证据。"""
    observed = observations(results)
    missing = []
    for key, item in observed.items():
        if key in FOLLOW_UP_READS:
            if not item.complete or type(results[key].get("backlog")) is not bool:
                missing.append(FOLLOW_UP_READS[key].label + "缺少有效核验结果")
        elif key in LABELS and not item.complete:
            missing.append(LABELS[key] + "未取得完整匹配证据")
    if any("SHORT" in item.triggers for item in observed.values()):
        missing.append("具体订单与缺货时点库存的关联记录")
    for action in options:
        if action not in results:
            if action in FOLLOW_UP_READS:
                missing.append("可核查" + FOLLOW_UP_READS[action].label)
            elif action in LABELS:
                missing.append("可核查" + LABELS[action])
    return list(dict.fromkeys(missing))
