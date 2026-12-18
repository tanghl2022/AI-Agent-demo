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
