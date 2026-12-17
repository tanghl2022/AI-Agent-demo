"""跨域诊断的内部契约。模型只能选目标，不能传入查询条件或设备命令。"""
from enum import StrEnum
import re


class DeviceGoal(StrEnum):
    OVERVIEW = "devices"
    ALARMS = "alarms"
    SINGLE = "device"


class FollowUp(StrEnum):
    STOP = "none"
    OPEN_OUTBOUND = "open_outbound"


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
    if task in ("warehouse", FollowUp.OPEN_OUTBOUND):
        return Specialist.OPERATIONS
    return None
