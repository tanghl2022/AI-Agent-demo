"""只读任务白名单、结构化模型契约和图状态。"""
from typing import Literal, TypedDict
from wms_agent.config import PLANNING
from ...models.diagnosis import DeviceGoal, FollowUp
from pydantic import BaseModel, ConfigDict, Field, create_model


from ..capabilities.descriptor import DIRECTORY, KNOWLEDGE

Capability = Literal[tuple(DIRECTORY)]
LABELS = {key: spec.label for key,spec in DIRECTORY.items()}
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
    # 扩展键由本轮能力目录校验，避免为每个 MCP 工具修改静态枚举。
    tasks: list[str] = Field(min_length=1, max_length=PLANNING.max_tasks)
    analysis: bool


def plan_contract(keys):
    """用本轮已授权键构建模型工具参数枚举，不把自由文本当成可调用的工具。"""
    return create_model("Plan", __base__=Plan,
                        tasks=(list[Literal[tuple(keys)]], Field(min_length=1, max_length=PLANNING.max_tasks)))


class Review(BaseModel):
    reassess: bool = False
    follow_up: FollowUp = Field(default=FollowUp.STOP, strict=False)
    model_config = ConfigDict(extra="forbid", strict=True)
    checks: list[Literal["timeline","tasks","throughput","shortage","receiving","counts"]] = Field(
        min_length=1, max_length=3)


class ExecutionPlan(BaseModel):
    """复合图唯一执行入口。只接受本轮目录内的任务，条件任务必须与首轮隔离。"""
    model_config = ConfigDict(extra="forbid", strict=True)
    tasks: list[str] = Field(max_length=PLANNING.max_tasks)
    objectives: tuple | None = None
    labels: dict[str, str] = Field(default_factory=lambda: dict(LABELS))
    scopes: dict[str, str] = Field(default_factory=dict)
    unfinished: list[str] = Field(default_factory=list)
    expected: list[str] | None = None
    deferred: list[str] = Field(default_factory=list)
    trigger: str | None = None
    analysis: bool
    fallback: bool
    notices: list[str]

    def validated(self):
        keys = self.tasks + self.deferred
        if (len(keys) > PLANNING.max_tasks or len(keys) != len(set(keys))
                or not set(keys + (self.expected or [])) <= self.labels.keys()
                or not set(self.unfinished) <= (set(keys) & {"shipments", "receipts"})
                or not self.scopes.keys() <= set(keys)):
            raise ValueError("执行计划超出绑定范围")
        return self.model_dump(exclude_none=True)


class Work(TypedDict, total=False):
    draft: dict
    text: str
    targets: list[str]
    scopes: dict[str, str]
    trigger: str
    deferred: list[str]
    unfinished: list[str]
    expected: list[str]
    supplemental: list[str]
    objectives: tuple
    material_pair: bool
    semantic_goal: str | None
    tasks: list[str]
    labels: dict[str, str]
    analysis: bool
    fallback: bool
    notices: list[str]
    results: dict
    signals: list[str]
    review: list[str]
    diagnosis: dict
    reassess: bool
    follow_up: FollowUp
    deadline: float
    decision_action: str
    runtime_stop: str
    predictions: list[tuple[str, ...]]
    remaining_checks: list[str]
    runtime_rounds: int
    review_progress: bool
    recovery_pending: bool
    recovery_used: bool
    checks: tuple
    stop_reason: str
    answer: str
    status: str
