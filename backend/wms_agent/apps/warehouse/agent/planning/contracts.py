"""只读任务白名单、结构化模型契约和图状态。"""
from typing import Literal, TypedDict
from wms_agent.config import PLANNING
from ...models.diagnosis import DeviceGoal, FollowUp
from pydantic import BaseModel, ConfigDict, Field


Capability = Literal["warehouse","stock","locations","receipts","shipments","holds","devices","alarms","device"]
LABELS = {"warehouse":"今日仓库概览", "stock":"物料库存", "locations":"物料库位",
          "receipts":"今日入库订单", "shipments":"今日出库订单", "holds":"物料预占明细",
          "devices":"演练设备概览", "alarms":"演练活动告警", "device":"演练单机状态"}
VCS = frozenset(DeviceGoal)
CHECKS = {
    "timeline":"核对真实设备故障起止时间与订单等待时段是否重叠。",
    "tasks":"通过出库单号、搬运任务号和设备编号核对受影响的订单。",
    "throughput":"对比故障前后同等负荷下的每小时出库量和订单等待时间。",
    "shortage":"先排查缺货及库存预占，区分备货不足与设备等待。",
    "receiving":"核对未完成入库的到货时间和上架进度。",
    "counts":"核查盘点差异单与对应的库存流水。",
}


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tasks: list[Capability] = Field(min_length=1, max_length=PLANNING.max_tasks)
    analysis: bool


class Review(BaseModel):
    follow_up: FollowUp = Field(default=FollowUp.STOP, strict=False)
    model_config = ConfigDict(extra="forbid", strict=True)
    checks: list[Literal["timeline","tasks","throughput","shortage","receiving","counts"]] = Field(
        min_length=1, max_length=3)


class Work(TypedDict, total=False):
    text: str
    semantic_goal: str | None
    tasks: list[str]
    analysis: bool
    fallback: bool
    notices: list[str]
    results: dict
    signals: list[str]
    review: list[str]
    diagnosis: dict
    follow_up: FollowUp
    stop_reason: str
    answer: str
    status: str
