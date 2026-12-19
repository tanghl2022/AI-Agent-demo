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
    # 仅用于本地召回，避免把口语示例重复发送给模型。
    search_phrases: tuple[str, ...] = ()


KNOWLEDGE = "knowledge"
DIRECTORY = {
    "warehouse": Descriptor("今日仓库概览", "本仓今日运行、收发量、异常和积压概况", "documents",
        search_phrases=("仓里忙不忙", "仓库忙不忙", "仓里怎么样")),
    "stock": Descriptor("物料库存", "库存数量、可用量、剩多少件", "investigation","material",(Evidence.STOCK,),("SHORT","HELD"),
        search_phrases=("多少能用", "还能用多少", "能动用多少")),
    "locations": Descriptor("物料库位", "存放位置、在哪取货", "investigation","material",(Evidence.POSITION,),
        search_phrases=("哪个货架", "放在哪儿", "存在哪儿", "去哪取")),
    "receipts": Descriptor("今日入库订单", "到货、收货和未入库明细", "documents",
        search_phrases=("没收完", "未收完", "没收齐", "没入完")),
    "shipments": Descriptor("今日出库订单", "发货、缺货、客户催货和未发走明细", "documents",
        search_phrases=("没发走", "没发完", "没出完", "发不出去")),
    "holds": Descriptor("物料预占明细", "占用、锁单、超期预占", "documents","material",investigates=("SHORT","HELD"),
        search_phrases=("谁占着", "哪些单占", "被谁占", "哪张单占", "哪个订单占", "占了哪些货")),
    "devices": Descriptor("演练设备概览", "演练设备在线与运行状态", "devices",
        search_phrases=("都在线", "机器概况", "设备都正常")),
    "alarms": Descriptor("演练活动告警", "演练设备异常、故障、报警", "devices",
        search_phrases=("在报错", "有报警", "还在报警", "哪里报错")),
    "device": Descriptor("演练单机状态", "指定编号设备的演练状态", "devices","device",
        search_phrases=("这台机器", "那台机器", "这台设备", "单机运行")),
    KNOWLEDGE: Descriptor("企业知识检索", "企业制度、岗位职责、公司要求、操作方法与审批依据，仅查资料", "rag",
        search_phrases=("公司规定", "找谁签字", "按规矩", "操作规程")),
}
# 仅使用本地登记、可按单一物料重新绑定的能力。动态工具不能自行声明进入此集合。
MATERIAL_VIEWS = frozenset(key for key, spec in DIRECTORY.items() if spec.requires == "material")
PROVIDES = {key: spec.provides for key,spec in DIRECTORY.items() if spec.provides}


def required(key):
    """未声明专用证据时，仅由同名能力自身的成功结果覆盖。"""
    return PROVIDES.get(key, (key,))[0]
