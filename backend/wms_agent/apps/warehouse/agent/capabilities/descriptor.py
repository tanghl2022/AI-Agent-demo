"""只读视图与证据契约。库存汇总只能由校验过物料的库存读取器提供。"""
from enum import StrEnum


class Evidence(StrEnum):
    STOCK = "inventory.summary"
    POSITION = "inventory.location"


PROVIDES = {
    "stock": (Evidence.STOCK,),
    "locations": (Evidence.POSITION,),
}


def required(key):
    """其他已注册能力暂以自身独立读取结果为证据，不允许跨工具代替。"""
    return PROVIDES.get(key, (key,))[0]
