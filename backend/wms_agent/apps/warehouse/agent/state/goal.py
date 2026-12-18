"""按原文建立物料目标。短语只作为证据，不能指定授权身份或工具参数。"""
import re
from dataclasses import dataclass
from ..capabilities.selector import FACETS
from ..devices import IDENTIFIER
from ..order_inquiry import MATERIAL
from ...models.records import TOPICS

DEMAND = re.compile("够不够|是否够|够用吗")
QUANTITY = re.compile(r"(?:还有|剩下?|有|可用|能用)?(?:几(?:件|箱|个)|多少)|数量|可用量")
POSITION = re.compile(r"(?:去|在|放|从)?(?:哪[儿里个]?|什么地方)(?:取|拿|领|放)?|位置")
OTHER = re.compile("不要|不用|别查|只查|不查|不需要|除了|无需|只要|每个|各个|各库位|分别有|哪个库位有|订单|设备|预占|流水|告警|流程|制度|出库|入库|如果|再查.*单")


@dataclass(frozen=True)
class Goal:
    key: str
    cue: str


def material_objectives(text):
    """仅合并两个独立维度。保留单库位数量、否定、条件及其他业务的原路由。"""
    codes = MATERIAL.findall(text)
    if len(codes) != 1 or IDENTIFIER.search(text) or OTHER.search(text) or any(t in text for t in TOPICS):
        return ()
    if re.search("库位(?:的)?(?:数量|有几|有多少)|多少(?:个)?库位|几个库位", text):
        return ()
    def match(key, pattern):
        hit = pattern.search(text)
        return hit[0] if hit else next((s for s in FACETS[key] if s in text), "")
    amount = match("stock", QUANTITY)
    place = match("locations", POSITION)
    if DEMAND.search(text):
        amount = DEMAND.search(text)[0]
    if not amount or not place or place in {"哪", "哪个"}:
        return ()
    return tuple(sorted((Goal("stock", amount), Goal("locations", place)), key=lambda g: text.index(g.cue)))
