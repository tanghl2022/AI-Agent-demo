"""仓储复核的能力范围和决策提示，业务方法由独立目录提供。"""
from functools import cache
import logging

from wms_agent.apps import skills
from ...models.diagnosis import FOLLOW_UP_READS
from ..capabilities.descriptor import DIRECTORY

ACTIONS = frozenset(key for key, spec in DIRECTORY.items() if spec.investigates).union(FOLLOW_UP_READS)
DECISION = ("优先区分竞争假设，核对可证伪的证据缺口。根据原目标与正反证据，在剩余预算内优先选能检验原因的动作，互相独立的可并查。"
            "证据已足够或不确定仅选 stop。不得生成参数，analysis=false。")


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
        return cosine(vector, terms(item.description + " " + item.body, True))
    groups = []
    for action in dict.fromkeys(actions):
        matches = [s for s in entries if s.action == action]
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


def decision_prompt(options):
    """方法正文仅供选择，不接受路径和调用参数。"""
    if not options:
        return ""
    return "\n".join([DECISION, "按下列方法键选择，针对同一动作只选一个方法。",
                      *(f"[{key}] {item.body}" for key, item in options.items())])


def prompt_for(actions) -> str:
    return decision_prompt(choices(actions, ""))
