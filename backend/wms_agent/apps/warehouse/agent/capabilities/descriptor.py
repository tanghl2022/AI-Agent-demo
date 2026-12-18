"""只读视图与证据契约。库存汇总只能由校验过物料的库存读取器提供。"""
from enum import StrEnum
from dataclasses import dataclass


class Evidence(StrEnum):
    STOCK = "inventory.summary"
    POSITION = "inventory.location"



@dataclass(frozen=True, slots=True)
class Descriptor:
    """只读语义元数据。外部服务提供的自由文本不进入模型目录。"""
    label: str
    description: str
    provider: str
    requires: str = ""
    provides: tuple[str, ...] = ()
    investigates: tuple[str, ...] = ()


KNOWLEDGE = "knowledge"
DIRECTORY = {
    "warehouse": Descriptor("今日仓库概览", "本仓今日运行、收发量、异常和积压概况", "documents"),
    "stock": Descriptor("物料库存", "库存数量、可用量、剩多少件", "investigation","material",(Evidence.STOCK,),("SHORT",)),
    "locations": Descriptor("物料库位", "存放位置、在哪取货", "investigation","material",(Evidence.POSITION,)),
    "receipts": Descriptor("今日入库订单", "到货、收货和未入库明细", "documents"),
    "shipments": Descriptor("今日出库订单", "发货、缺货、客户催货和未发走明细", "documents"),
    "holds": Descriptor("物料预占明细", "占用、锁单、超期预占", "documents","material",investigates=("SHORT",)),
    "devices": Descriptor("演练设备概览", "演练设备在线与运行状态", "devices"),
    "alarms": Descriptor("演练活动告警", "演练设备异常、故障、报警", "devices"),
    "device": Descriptor("演练单机状态", "指定编号设备的演练状态", "devices","device"),
    KNOWLEDGE: Descriptor("企业知识检索", "企业制度、岗位职责、公司要求、操作方法与审批依据，仅查资料", "rag"),
}
PROVIDES = {key: spec.provides for key,spec in DIRECTORY.items() if spec.provides}


def required(key):
    """未声明专用证据时，仅由同名能力自身的成功结果覆盖。"""
    return PROVIDES.get(key, (key,))[0]
