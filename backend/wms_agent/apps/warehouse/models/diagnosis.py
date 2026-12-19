"""跨域诊断的内部契约。模型只能选目标，不能传入查询条件或设备命令。"""
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal
import re


class DeviceGoal(StrEnum):
    OVERVIEW = "devices"
    ALARMS = "alarms"
    SINGLE = "device"


class FollowUp(StrEnum):
    STOP = "none"
    OPEN_OUTBOUND = "open_outbound"
    OPEN_INBOUND = "open_inbound"


@dataclass(frozen=True)
class FollowUpRead:
    """补查查询模板由应用持有，不接收模型提供的日期、参数或名称。"""
    kind: str
    direction: str
    evidence: str
    check: str

    @property
    def label(self):
        return f"今日未完成{self.direction}"


TODAY_RECEIPTS = "today_receipts"

FOLLOW_UP_READS = {
    FollowUp.OPEN_OUTBOUND: FollowUpRead("shipments", "出库", "has_outbound", "待料、拣选和输送"),
    FollowUp.OPEN_INBOUND: FollowUpRead("receipts", "入库", "has_inbound", "到货、验收和上架"),
}

# 复用收发查询契约，模型只能填能力键，不能把原文或订单号当作筛选指令。
ORDER_NAMES = {spec.kind: spec.direction for spec in FOLLOW_UP_READS.values()}
OrderKey = Literal[tuple(ORDER_NAMES)]


class Specialist(StrEnum):
    DEVICE = "设备分析"
    OPERATIONS = "仓库运营"


OUTBOUND = re.compile("出库|发货|出货|发运")
MIN_DIAGNOSIS_CONFIDENCE = 0.8
MAX_CUE_LENGTH = 80
CUE_COUNT = 2  # 一个业务问题和一个设备线索


def specialist_for(task):
    """执行过程与结束摘要共享专业分工。"""
    if task in tuple(DeviceGoal):
        return Specialist.DEVICE
    if task == "warehouse" or task in FOLLOW_UP_READS:
        return Specialist.OPERATIONS
    return None
