"""按运营证据复核条件分支。仅能从本轮尚未执行的明确目标中选择。"""
import re
from langgraph.runtime import Runtime
from .contracts import Work, VCS, plan_contract
from .collection import collect
from .planner import infer

CONDITION = re.compile(r"如果|若有|一旦|要是")
# 文案对应运营子代理提供的已授权布尔证据。未命中不解释为业务数值为零。
SIGNALS = {"today_shortage":"今日缺货", "overdue_hold":"超期预占",
           "receiving":"未完成入库", "counts":"今日盘点差异"}


CONSEQUENCE = re.compile("再|则|就|才")


def trigger(text):
    """仅对可由运营证据准确验证的条件走快捷路径。"""
    if len(CONDITION.findall(text)) != 1:
        return None
    predicate = CONSEQUENCE.split(CONDITION.split(text)[1], maxsplit=1)[0].strip(" ，,").removeprefix("有")
    if predicate == "缺货":
        predicate = SIGNALS["today_shortage"]
    return next((key for key, label in SIGNALS.items() if label == predicate), None)


def conditional(text):
    marker = CONDITION.search(text)
    return bool(marker and CONSEQUENCE.search(text, marker.end()))


def clauses(text):
    """明确条件句保留前后原文，去掉谓词，防止将条件本身当成第三项读取。"""
    if not conditional(text) or not trigger(text):
        return []
    head, tail = CONDITION.split(text)
    parts = CONSEQUENCE.split(tail, maxsplit=1)
    if len(parts) != 2:
        return []
    return [head.strip(" ，,。？?"), parts[1].strip(" ，,。？?")]


def business_targets(text, targets, draft):
    """仅剔除被重复摘录、没有分配能力的尾部调查要求，明确条件仍交由 split 校验。"""
    if (not draft.get("analysis") or not conditional(text) or trigger(text)
            or len(targets) < 2 or len(draft.get("tasks", ())) != len(targets) - 1):
        return targets
    marker = CONDITION.search(text)
    head, tail = text[:marker.start()], text[marker.start():]
    from .routing import ORDER, EQUIPMENT
    from .policy import POLICY
    if ORDER.search(tail) or EQUIPMENT.search(tail) or POLICY.search(tail):
        return targets
    if tail.startswith(targets[-1]) and all(cue in head for cue in targets[:-1]):
        return targets[:-1]
    return targets


def split(text, targets, tasks, investigate=False):
    """只处理一个正向条件，先查运营，再判断其余目标。无法绑定时不提前读取。"""
    if not conditional(text):
        return {}
    if investigate and not trigger(text) and len(CONDITION.findall(text)) == 1:
        # 调查要求不能授权提前执行条件之后的任何新查询。
        from ..order_inquiry import MATERIAL
        from ..devices import IDENTIFIER
        head, tail = CONDITION.split(text)
        if MATERIAL.search(tail) or IDENTIFIER.search(tail):
            return None
        return {} if all(cue in head for cue in targets) else None
    if (tasks[0] != "warehouse" or VCS.intersection(tasks) or len(CONDITION.findall(text)) != 1
            or re.search("没有|无缺货|不存在|未出现|否则|或者|并且", text)):
        return None
    tail = CONDITION.split(text)[1]
    parts = CONSEQUENCE.split(tail, maxsplit=1)
    if len(parts) != 2 or targets[0] not in CONDITION.split(text)[0] or not all(cue in parts[1] for cue in targets[1:]):
        return None
    flag = trigger(text)
    if not flag:
        return None
    return dict(trigger=flag, deferred=tasks[1:], tasks=tasks[:1])


async def reconsider(state: Work, runtime: Runtime):
    """复核只发送本地标签与已命中信号，失败保留首轮结果且不重试。"""
    first = state["results"].get("warehouse", {})
    trigger = state["trigger"]
    pending = state["deferred"]
    labels = {k: state["labels"][k] for k in pending if k not in state["results"]}

    def stop(reason):
        return dict(notices=[*state["notices"], "未补查：" + reason])

    if first.get("status") != "SUCCESS":
        return stop("首轮证据不完整。")
    if trigger not in first.get("evidence", {}).get("flags", []):
        return stop("未取得满足条件的证据（" + SIGNALS[trigger] + "）。")
    if not labels:
        return stop("没有新的可查目标。")
    proposal = await infer(runtime.context.planner, plan_contract([*labels, "stop"]),
        "根据实际信号从用户指定的候选中选择相关补查，无法支持则只选 stop。analysis=false。",
        f"命中{SIGNALS[trigger]}，候选{labels}")
    if not proposal or "stop" in proposal.tasks:
        return stop("复核停止或推理预算不足。")
    extra = list(dict.fromkeys(proposal.tasks))
    more = await collect({**state, "tasks":extra}, runtime)
    notes = list(state["notices"])
    skipped = [labels[k] for k in labels if k not in extra]
    if skipped:
        notes.append("未补查：" + "、".join(skipped))
    return dict(tasks=[*state["tasks"], *extra], results={**state["results"], **more["results"]},
                signals=state["signals"] + more["signals"], notices=notes)
