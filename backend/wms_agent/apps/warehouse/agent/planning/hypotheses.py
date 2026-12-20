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
        valid = observed[action].confirms("backlog", value)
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


def predicates(actions):
    """从候选读取器可验证的字段生成命题。模型自行组合正反预测。"""
    from ...models.diagnosis import FOLLOW_UP_READS
    fields = {"stock": {"active_hold": "有预占", "frozen": "有冻结"},
              "holds": {"active_hold": "有预占"}}
    for action, spec in FOLLOW_UP_READS.items():
        fields[action] = {"backlog": "有" + spec.label}
    return {f"{action}.{label}={word}": (action, field, expected, label)
            for action in actions for field, label in fields.get(action, {}).items()
            for word, expected in (("是", True), ("否", False))}


def forecast_contract(methods, options):
    """预测为可选字段，不改变本轮动作枚举。"""
    from pydantic import create_model, Field
    from typing import Literal
    from .contracts import plan_contract
    from .decision import Action
    schema = plan_contract([*methods, Action.VERIFY.value, Action.FINISH.value])
    possible = predicates(dict.fromkeys(item.action for item in options.values()))
    if not possible:
        return schema
    claims = list[Literal[tuple(possible)]]
    def field(description):
        return Field(default_factory=list, max_length=len(possible) // 2, description=description)
    return create_model("ForecastPlan", __base__=schema,
                        predictions=(claims, field("同一假设下应同时成立的预测，仅选本次要读的动作")),
                        alternative=(claims, field("可选竞争假设，至少一个相同字段的预测值相反")))


def prediction_groups(proposal, actions):
    """只有对同一核验字段给出相反预期，才构成可区分的竞争假设。"""
    primary = bind_predictions(proposal, actions)
    if not primary:
        return []
    other = bind_predictions(proposal, actions, "alternative")
    allowed = predicates(actions)
    expected = {allowed[key][:2]: allowed[key][2] for key in primary}
    competing = any(allowed[k][:2] in expected and expected[allowed[k][:2]] != allowed[k][2] for k in other)
    return [primary, other] if competing else [primary]


def bind_predictions(proposal, actions, group_name="predictions"):
    """拒绝未选动作和自相矛盾的预测，保留合法读取。"""
    allowed = predicates(actions)
    group = tuple(dict.fromkeys(getattr(proposal, group_name, ())))
    if not group or not set(group) <= allowed.keys():
        return ()
    if len({allowed[key][:2] for key in group}) != len(group):
        return ()
    return group


def verify_predictions(groups, results, labels):
    """从本轮完整结果重算预测，禁止回显模型自由文本或用查询失败证伪。"""
    from ..state.observation import observations
    observed = observations(results)
    allowed = predicates(results.keys() & labels.keys())
    lines = []
    for group in groups:
        if not group or not set(group) <= allowed.keys():
            continue
        names, values = [], []
        for key in group:
            action, field, expected, label = allowed[key]
            item = observed[action]
            value = results[action].get(field) if field == "backlog" else getattr(item, field)
            names.append(f"{labels[action]}（{label}={'是' if expected else '否'}）")
            # 未结清单为空时，已校验的总数为零可以反驳“有未结”，不代表交接成功。
            values.append(value == expected if item.confirms(field, value) else None)
        verdict = "存在反证" if False in values else "证据不足" if None in values else "本次记录符合预测"
        lines.append("与".join(names) + " → " + verdict + "，不据此认定因果。")
    return lines
