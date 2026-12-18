"""仓储复核的能力范围和决策提示，业务方法由独立目录提供。"""
from functools import cache
import logging

from wms_agent.apps import skills
from ...models.diagnosis import FOLLOW_UP_READS
from ..capabilities.descriptor import DIRECTORY

ACTIONS = frozenset(key for key, spec in DIRECTORY.items() if spec.investigates).union(FOLLOW_UP_READS)
DECISION = ("根据原目标与正反证据，在剩余预算内优先选能检验原因的动作，互相独立的可并查。"
            "证据已足够或不确定仅选 stop。不得生成参数，analysis=false。")


@cache
def catalog() -> skills.Catalog:
    """每进程首次复核时发现，随应用重启更新。仅缓存静态方法。"""
    return skills.discover(skills.WAREHOUSE_ROOT, ACTIONS)


def prompt_for(actions) -> str:
    """方法缺失或目录损坏时停止补查，已有结果仍进入核验。"""
    try:
        methods = catalog().methods(actions)
    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning("业务 Skills 目录不可用 %s", exc)
        return ""
    return "\n".join([DECISION, *methods]) if methods else ""
