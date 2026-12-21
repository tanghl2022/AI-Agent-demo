"""当前仓交接前的未结单据核对。单据状态不能替代现场交接记录。"""
import re

from ...models.diagnosis import FOLLOW_UP_READS
from .decision import Action, decide

_REQUEST = re.compile(r"(?:请|帮我|请帮我)?(?:查一下|查看|核对一下|核对|查询)?(?:今日|今天)(?:的)?(?:本仓)?(?P<direction>入库|出库|收发|出入库)?交接(?:核对清单|核对|清单|预核|前(?:请)?(?:核对|查一下)(?:单据和)?关联作业|关联作业)(?:[。？！!?])?")


def targets(text):
    match = _REQUEST.fullmatch(text.strip())
    if not match:
        return ()
    direction = match["direction"]
    return tuple(key.value for key, spec in FOLLOW_UP_READS.items()
                 if not direction or direction in ("收发", "出入库") or direction == spec.direction)


def prepare(keys, access, who):
    """仅从已登记、实际可用的本仓单据读取器绑定目标。"""
    enabled = (who and who.get("warehouse") and "inventory:read" in who.get("permissions", ())
               and access.documents)
    available = {key.value: key.value for key in FOLLOW_UP_READS} if enabled else {}
    decision = decide(keys, available, {})
    if decision.action != Action.READ:
        return dict(tasks=[], analysis=False, fallback=False, notices=["当前仓未授权或未启用交接单据查询。"])
    labels = {key: FOLLOW_UP_READS[key].label for key in decision.keys}
    return dict(tasks=list(decision.keys), labels=labels, scopes=labels,
                analysis=False, fallback=False, notices=[])


def summary(state):
    """按实际取得的证据逐项标注，空结果与失败分开统计。"""
    from .coverage import coverage
    items = coverage(state)
    lines = []
    for goal in items:
        key = goal["capability"]
        row = state["results"].get(key, {})
        if not goal["covered"] or type(row.get("backlog")) is not bool:
            outcome = "未核实，不能按零条处理"
        elif row.get("policy_scope", {}).get("truncated"):
            outcome = "存在未结记录，" + goal["progress"]
        elif row["backlog"]:
            outcome = "有未结单据，请核对单号、物料与实际数量"
        else:
            outcome = "未查到未结单据"
        lines.append(f"- {FOLLOW_UP_READS[key].direction}　{outcome}")
    count = sum(goal["covered"] for goal in items)
    return "\n".join([f"**今日交接核对**　单据查询成功 {count}/{len(items)}", *lines,
        "仅覆盖本仓今日未结单据。关联仓内作业按单据物料行核对，最近创建的一笔不能代表全部作业。本次核对缺少交接凭证，可按单号另查交接记录。不能据此确认实物已交接、已签收或交接已逾期。"])
