"""只从随应用交付的显式注册表加载调查方法，不解析外部路径或执行脚本。"""
from functools import cache
from importlib.resources import files
from types import MappingProxyType

from ...models.diagnosis import FollowUp


METHODS = MappingProxyType({
    "stock": "stock.md",
    "holds": "holds.md",
    FollowUp.OPEN_INBOUND: "inbound.md",
    FollowUp.OPEN_OUTBOUND: "outbound.md",
})
DECISION = ("根据原目标与正反证据，在剩余预算内优先选能检验原因的动作，互相独立的可并查。"
            "证据已足够或不确定仅选 stop。不得生成参数，analysis=false。")


@cache
def _read(name: str) -> str:
    """只缓存包内静态方法文本，更新随应用重启生效。"""
    return files(__package__).joinpath("skills", name).read_text(encoding="utf8").strip()


def prompt_for(actions) -> str:
    """输入已绑定候选。方法缺失时保留已有结果并停止本轮复核。"""
    try:
        methods = [_read(METHODS[key]) for key in dict.fromkeys(actions)]
    except (KeyError, OSError, UnicodeError):
        return ""
    if not methods or not all(methods):
        return ""
    return "\n".join([DECISION, *methods])
