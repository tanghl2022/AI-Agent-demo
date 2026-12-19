from enum import Enum
from typing import Annotated
from wms_agent.config import PLANNING
from ...models.diagnosis import DeviceGoal, CUE_COUNT, OrderKey, MAX_CUE_LENGTH

from pydantic import BaseModel, Field


class IntentType(str, Enum):

    QUERY_STOCK = "QUERY_STOCK"

    QUERY_LOCATION = "QUERY_LOCATION"

    FREEZE_INVENTORY = "FREEZE_INVENTORY"

    COMPOUND_READ = "COMPOUND_READ"
    VCS_DEMO = "VCS_DEMO"
    INVENTORY_RECORDS = "INVENTORY_RECORDS"
    DAILY_OVERVIEW = "DAILY_OVERVIEW"
    KNOWLEDGE = "KNOWLEDGE"
    HOLD_DETAILS = "HOLD_DETAILS"
    SHIPMENT_OPEN = "SHIPMENT_OPEN"
    RECEIPT_OPEN = "RECEIPT_OPEN"

    CANCEL = "CANCEL"
    UNKNOWN = "UNKNOWN"

    INVENTORY_ANALYSIS = "INVENTORY_ANALYSIS"


class StockQueryFocus(str, Enum):
    SUMMARY = "SUMMARY"
    TOTAL_QTY = "TOTAL_QTY"
    RESERVED_QTY = "RESERVED_QTY"
    FROZEN_QTY = "FROZEN_QTY"
    AVAILABLE_QTY = "AVAILABLE_QTY"


class Exclusion(BaseModel):
    """模型只可缩小本轮候选，不能用排除片段创建工具或生成参数。"""
    cue: str = Field(min_length=2, max_length=MAX_CUE_LENGTH)
    capability: str


class IntentResult(BaseModel):
    """
    当前这一轮用户输入的结构化识别结果。
    """

    intent: IntentType
    diagnosis_goal: DeviceGoal | None = None

    anomaly_condition: str | None = Field(default=None, min_length=2, max_length=MAX_CUE_LENGTH,
        description="仅在发现异常后才继续调查时，摘录原文中的条件，其他情况留空")
    exclusions: list[Exclusion] = Field(default_factory=list, max_length=PLANNING.max_tasks)
    capabilities: list[str] = Field(default_factory=list, max_length=PLANNING.max_tasks)
    tool_queries: list[Annotated[str, Field(max_length=MAX_CUE_LENGTH)]] = Field(
        default_factory=list, max_length=PLANNING.max_tasks)
    investigate: bool = Field(default=False, description="要求根据证据自主调查，且未指定条件成立后才执行的具体查询")
    unfinished: list[OrderKey] = Field(default_factory=list, max_length=PLANNING.max_tasks)
    targets: list[str] = Field(default_factory=list, max_length=PLANNING.max_tasks)
    diagnosis_cues: list[str] = Field(default_factory=list, max_length=CUE_COUNT)

    confidence: float = Field(
        ge=0.0,
        le=1.0,
    )

    material_code: str | None = None

    quantity: int | None = None

    location_code: str | None = None

    query_focus: list[StockQueryFocus] = Field(default_factory=list)
