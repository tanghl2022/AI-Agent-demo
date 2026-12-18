"""仅判断当前库存限制迹象，不从实时状态还原历史订单因果。"""
from dataclasses import dataclass
from enum import StrEnum


class Finding(StrEnum):
    PRESENT = "有记录支持"
    ABSENT = "本次查询未见"
    UNKNOWN = "缺少有效证据"
    CONFLICT = "记录不一致，请核对查询时点和筛选范围"


@dataclass(frozen=True)
class Check:
    subject: str
    finding: Finding
    sources: tuple[str, ...]


def assess(observed):
    """仅比较已取得的明确布尔事实，缺失或截断不能当成零。"""
    checks = []
    for field, subject in (("active_hold", "存在预占"), ("frozen", "存在冻结库存")):
        facts = {key: getattr(item, field) for key, item in observed.items()
                 if item.complete and getattr(item, field) is not None}
        values = set(facts.values())
        if not values:
            finding = Finding.UNKNOWN
        elif len(values) > 1:
            finding = Finding.CONFLICT
        else:
            finding = Finding.PRESENT if True in values else Finding.ABSENT
        checks.append(Check(subject, finding, tuple(facts)))
    return tuple(checks)


def verified_lines(checks, results, labels):
    """展示前重验当前事实、来源和判断；失效或未登记的引用不进入答复。"""
    from ..state.observation import observations
    valid = assess(observations(results))
    lines = []
    for check in checks:
        if check not in valid or not all(key in labels for key in check.sources):
            continue
        source = "、".join(labels[key] for key in check.sources)
        suffix = f"（依据：{source}）" if source else ""
        lines.append(f"- {check.subject}：{check.finding.value}{suffix}")
    return lines


def compare(results):
    """并列评估当前限制与未结迹象。反证仅在该读取范围内有效。"""
    from ..state.observation import observations
    from ...models.diagnosis import FOLLOW_UP_READS
    observed = observations(results)
    comparisons = {}
    if any(item.active_hold is not None or item.frozen is not None or "SHORT" in item.triggers
           for item in observed.values()):
        for check in assess(observed):
            comparisons[check.subject] = check.finding
    for action, spec in FOLLOW_UP_READS.items():
        if action not in results:
            continue
        row = results[action]
        value = row.get("backlog")
        valid = observed[action].complete and type(value) is bool
        comparisons[spec.label] = (Finding.UNKNOWN if not valid else
                                   Finding.PRESENT if value else Finding.ABSENT)
    return comparisons


def competing_lines(results):
    """区分并存、反证、缺失和来源冲突，不给未经证实的原因排概率。"""
    findings = compare(results)
    lines = []
    if Finding.CONFLICT in findings.values():
        return ["来源有冲突，暂缓判断主因，先核对查询时点和范围。"]
    positive = [key for key, finding in findings.items() if finding == Finding.PRESENT]
    negative = [key for key, finding in findings.items() if finding == Finding.ABSENT]
    if len(positive) > 1:
        lines.append("、".join(positive) + "均有记录，尚不能区分主因。")
    if negative:
        lines.append("当前记录不支持“" + "、".join(negative) + "”，不能据此排除历史情况。")
    return lines
