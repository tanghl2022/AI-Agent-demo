"""仓储复核的能力范围和决策提示，业务方法由独立目录提供。"""
from functools import cache
import logging

from wms_agent.apps import skills
from ...models.diagnosis import FOLLOW_UP_READS
from ..capabilities.descriptor import MATERIAL_VIEWS

ACTIONS = MATERIAL_VIEWS.union(FOLLOW_UP_READS)
DECISION = ("有 predictions 字段时，可为所选动作组合正反预测，需要反证时用 alternative 给出相反预测。优先区分竞争假设，核对可证伪的证据缺口。根据原目标与正反证据，在剩余预算内优先选能检验原因的动作，互相独立的可并查。"
            "已有记录需对照核验可单选 verify，证据已足够或不确定仅选 stop。不得生成参数，analysis=false。")


@cache
def catalog() -> skills.Catalog:
    """每进程首次复核时发现，随应用重启更新。仅缓存静态方法。"""
    return skills.discover(skills.WAREHOUSE_ROOT, ACTIONS)


def choices(actions, query, snapshot=None):
    """同一动作有多个方法时按语义排序并提供独立选项，任何选择只映射回原动作。"""
    from wms_agent.apps.knowledge.index import terms, cosine
    from wms_agent.config import PLANNING
    try:
        entries = (snapshot or catalog()).entries
    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning("业务 Skills 目录不可用 %s", exc)
        return {}
    vector = terms(query, True)
    def score(item):
        return cosine(vector, terms(item.description + " " + item.body.splitlines()[0], True))
    groups = []
    for action in dict.fromkeys(actions):
        # 仅投影本轮合法动作，模型无法从共享方法键推导额外权限。
        matches = [s.model_copy(update={"action":action, "also_for":()})
                   for s in entries if action in s.actions]
        if not matches:
            return {}
        groups.append(sorted(matches, key=score, reverse=True))
    # 每个授权动作先保留一个方法，再填充同动作的其他相关方法。
    groups.sort(key=lambda group: score(group[0]), reverse=True)
    ranked = {}
    for index in range(PLANNING.search_limit):
        for group in groups:
            if index >= len(group):
                continue
            item = group[index]
            key = item.action if len(group) == 1 else f"{item.action}/{item.name}"
            ranked[key] = item
            if len(ranked) >= PLANNING.search_limit:
                return ranked
    return ranked


def decision_prompt(options, query=""):
    """方法正文仅供选择，不接受路径和调用参数。"""
    if not options:
        return ""
    groups = {}
    for key, item in options.items():
        body = item.instructions(query)
        if not body:
            return ""
        groups.setdefault((item.name, body), []).append(key)
    return "\n".join([DECISION, "按方法键选择，同一方法可用于多个动作，按需分别选择。每个动作只选一个方法。",
                      *(f"[{'、'.join(keys)}] {body}" for (_, body), keys in groups.items())])


def prompt_for(actions) -> str:
    return decision_prompt(choices(actions, ""))


def discover_methods(actions, query, snapshot):
    """先以方法描述增强工具召回，再为入选动作分配方法名额。"""
    from ..capabilities.search import search
    hints = {key: [item.description for item in snapshot.entries if key in item.actions]
             for key in actions}
    shortlist = search(query, actions, record=False, hints=hints)
    options = choices(shortlist, query, snapshot)
    priority = {key: rank for rank, key in enumerate(shortlist)}
    return shortlist, dict(sorted(options.items(), key=lambda pair: priority[pair[1].action]))
