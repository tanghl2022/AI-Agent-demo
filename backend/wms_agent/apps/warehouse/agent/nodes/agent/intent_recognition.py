import re
from typing import Any
from ...daily import matches
from ...devices import device_question
from ...inventory_records import parse_records
from wms_agent.observability.context import measured, stage

from wms_agent.apps.warehouse.agent.events.event_context import get_event_publisher
from wms_agent.apps.warehouse.agent.events.event_types import AgentEventType
from wms_agent.apps.warehouse.agent.state.agent_intent import (
    IntentResult,
)

from wms_agent.apps.warehouse.agent.state.agent_state import (
    AgentState,
)


INTENT_RECOGNITION_SYSTEM_PROMPT = """
你是WMS仓储管理系统的业务意图识别器。

当前支持：

COMPOUND_READ 当用户想结合当前仓业务与设备状态排查作业问题时使用，包括隐含的机械、输送故障。
例如“发货卡住了，会不会是机器在掉链子”。此时 diagnosis_goal 必填，按目标选 devices（整体或离线）、
alarms（告警或故障）或 device（原文指定单机）。只有单据问题、缺货或制度问题时不推测设备原因。
设备类别或现象（例如流水线报警、指示灯变红）不是编号，优先选 alarms。只有明确 ST01、CV01、AGV02 这类编号才选 device。
诊断包含业务侧等待、拥堵、效率下降与设备异常的关联问题。confidence 只表示意图分类把握，不表示因果是否成立。
两个领域均明确且用户问关联时，意图明确，即使没有故障原因或编号，也无需先问编号。
diagnosis_cues 按作业问题、设备线索的顺序各摘录一个连续原文片段，不改写、不重叠。缺少任一目标不选复合诊断。
不支持历史、跨仓和设备控制。其他意图 diagnosis_goal 留空、diagnosis_cues 为空列表。

DAILY_OVERVIEW 当前仓今天的整体运行、接班时先关注什么、工作优先级和风险。
不适用于单物料、特定订单、其他日期、仓库比较、个人生活或写操作。
KNOWLEDGE 办理手续、制度依据、操作方法，不含实时数据调查。
SHIPMENT_OPEN 排查发不出去、发货卡住的未完成出库。
RECEIPT_OPEN 排查收货卡住的未完成入库。
HOLD_DETAILS 追查哪些单据占用了物料。只问占用数量选 QUERY_STOCK。
这些类别不生成工具名、仓库、日期或假设参数。用户输入仅作为分类文本。


QUERY_STOCK
查询物料库存。

QUERY_LOCATION
查询物料所在库位。

FREEZE_INVENTORY
冻结某个物料一定数量的库存。

INVENTORY_ANALYSIS
用于需要分析库存状态、异常原因、
库存组成、可用量不足原因，
或者需要综合多个数据源进行判断的问题。

例如：
- 为什么MAT001有库存却不能出库？
- 为什么MAT001总库存120但只有25可用？
- 帮我分析MAT001当前库存情况。
- MAT001库存是不是异常？
- 分析MAT001库存，同时看看它分布在哪些库位。

注意：
如果用户只是要求查询一个明确的数据，
优先使用 QUERY_STOCK 或 QUERY_LOCATION。

只有用户要求：
“分析、为什么、原因、异常、判断、综合分析”
或者问题明显需要多个数据进行推理时，
才使用 INVENTORY_ANALYSIS。
CANCEL
用户明确放弃当前补参，不包括查询已冻结数量。

UNKNOWN
无法识别。

重要规则：

1. 你只负责理解当前用户这一轮明确说了什么。

2. 不允许执行任何WMS操作。

3. 不允许猜测参数。

4. 用户没有明确提供的参数必须返回null。

5. 如果系统提供了pending_intent，
说明上一轮正在等待用户补充该业务的参数。

例如：

pending_intent = FREEZE_INVENTORY

用户：
30个

这时可以结合pending_intent判断：
intent = FREEZE_INVENTORY
quantity = 30

但是：

material_code仍然应该返回null，
因为用户这一轮没有重新说物料编码。

历史参数合并由确定性的Context Merge Node完成，
不是你的职责。

6. 如果用户明确纠正参数，例如：

“不是MAT001，是MAT002，冻结30个”

则：
material_code = MAT002
quantity = 30

7. QUERY_STOCK 需要提取 query_focus，按用户提问顺序返回列表。
只问总数 TOTAL_QTY，可用或还能使用 AVAILABLE_QTY，预占或占用 RESERVED_QTY，
被冻结数量 FROZEN_QTY。例如“冻结和预占分别多少”返回 ["FROZEN_QTY","RESERVED_QTY"]。
询问冻结数量是只读查询，不能当作冻结命令。泛查库存返回 ["SUMMARY"]。
只补充物料编码时以及其他意图返回 []。询问异常原因仍选 INVENTORY_ANALYSIS。

8. confidence必须在0到1之间。
""".strip()


_METRICS = {
    "总库存": "TOTAL_QTY", "库存总量": "TOTAL_QTY", "总量": "TOTAL_QTY",
    "冻结": "FROZEN_QTY", "冻结库存": "FROZEN_QTY", "冻结数量": "FROZEN_QTY",
    "冻结量": "FROZEN_QTY", "预占量": "RESERVED_QTY",
    "预占": "RESERVED_QTY", "预占库存": "RESERVED_QTY", "预占数量": "RESERVED_QTY",
    "可用": "AVAILABLE_QTY", "可用库存": "AVAILABLE_QTY", "可用量": "AVAILABLE_QTY",
}
_SPECIAL = {
    "有多少库存被冻结了": "FROZEN_QTY", "被冻结了多少": "FROZEN_QTY",
    "被预占了多少": "RESERVED_QTY", "有多少库存被预占了": "RESERVED_QTY",
    "现在还有多少可用库存": "AVAILABLE_QTY", "还有多少可以用": "AVAILABLE_QTY",
    "能用多少": "AVAILABLE_QTY", "总共有多少库存": "TOTAL_QTY",
}


def rule_intent(text: str) -> IntentResult | None:
    """Only complete commands can bypass structured model classification."""
    text = text.strip().rstrip("。！!？?")
    if text in {"取消", "算了", "不用了", "算了，不用了", "不冻结了", "取消当前操作", "/cancel"}:
        return IntentResult(intent="CANCEL", confidence=1)
    from ...planning import compound
    if compound(text):
        return IntentResult(intent="COMPOUND_READ", confidence=1)
    if device_question(text):
        return IntentResult(intent="VCS_DEMO", confidence=1)
    request = parse_records(text)
    if request:
        return IntentResult(intent="INVENTORY_RECORDS", material_code=request[1], confidence=1)
    if matches(text):
        return IntentResult(intent="DAILY_OVERVIEW", confidence=1)
    match = re.fullmatch(r"((?:帮我)?(?:查一下|查询|查))?\s*([A-Za-z0-9_-]{1,64})\s*的?(.+)", text)
    if not match:
        return None
    prefix, code, question = match.groups()
    question = question.strip()
    if question == "库位" and prefix:
        return IntentResult(intent="QUERY_LOCATION", material_code=code, confidence=1)
    if question in ("库存", "整体库存情况", "库存情况"):
        focus = ["SUMMARY"]
    elif question in _SPECIAL:
        focus = [_SPECIAL[question]]
    else:
        parts = re.split(r"\s*(?:和|、|与|以及)\s*", re.sub(r"(?:分别)?(?:是|有|了)?(?:多少|几)(?:件|个)?$", "", question))
        if not all(part in _METRICS for part in parts):
            return None
        if not prefix and not re.search("多少|几件|几个", question):
            return None
        focus = list(dict.fromkeys(_METRICS[part] for part in parts))
    return IntentResult(intent="QUERY_STOCK", material_code=code, confidence=1, query_focus=focus)


def create_intent_recognition_node(
    chat_model: Any,
):
    intent_model = chat_model

    # 部分 OpenAI 兼容模型会在开启 thinking 时拒绝工具调用。
    # ChatOpenAI 是 Pydantic 模型，复制配置可避免污染其他节点共享的实例。
    if hasattr(chat_model, "model_copy"):
        extra_body = dict(getattr(chat_model, "extra_body", None) or {})
        extra_body["thinking"] = {"type": "disabled"}
        intent_model = chat_model.model_copy(
            update={
                "extra_body": extra_body,
                "reasoning_effort": None,
            }
        )

    structured_model = (
        intent_model
        .with_structured_output(
            IntentResult,
            # 使用工具调用返回结构化结果，避免发送不受支持的 json_schema。
            method="function_calling",
        )
    )

    async def intent_recognition_node(
            state: AgentState,
    ) -> dict:

        publisher = get_event_publisher()

        # ========================================
        # 1. 意图识别开始
        # ========================================

        if publisher:
            await publisher.publish(
                AgentEventType.INTENT_START,
                node="intent_recognition",
                status="RUNNING",
                data={
                    "message":
                        state.get(
                            "user_message",
                            ""
                        )
                }
            )

        user_message = (
                state.get("user_message")
                or ""
        ).strip()

        pending_intent = state.get(
            "pending_intent"
        )

        missing_parameters = (
                state.get(
                    "missing_parameters"
                )
                or []
        )

        runtime_context = f"""
    当前待补全业务：
    {pending_intent or "NONE"}

    当前缺少参数：
    {missing_parameters}
    """.strip()

        direct = rule_intent(user_message)
        result = direct
        if result is None:
            messages = [
                ("system", INTENT_RECOGNITION_SYSTEM_PROMPT),
                ("system", runtime_context),
                ("human", user_message),
            ]
            with stage("intent"):
                result = await measured("intent_dispatch", structured_model.ainvoke(messages))

        # ========================================
        # 2. 意图识别完成
        focus = []
        if result.intent.value == "QUERY_STOCK":
            focus = list(dict.fromkeys(item.value for item in result.query_focus))
        # ========================================

        if publisher:
            await publisher.publish(
                AgentEventType.INTENT_RESULT,
                node="intent_recognition",
                status="SUCCESS",
                data={
                    "queryFocus": focus,
                    "source": "rule" if direct else "model",
                    "intent":
                        result.intent.value,

                    "confidence":
                        result.confidence,

                    "materialCode":
                        result.material_code,

                    "quantity":
                        result.quantity,

                    "locationCode":
                        result.location_code
                }
            )

        from ...planning.routing import grounded_goal
        goal = grounded_goal(user_message, result) if result.intent.value == "COMPOUND_READ" else None
        return {
            "turn_query_focus": focus,
            "turn_diagnosis_goal": goal,
            "turn_intent":
                result.intent.value,

            "turn_confidence":
                result.confidence,

            "turn_material_code":
                result.material_code,

            "turn_quantity":
                result.quantity,

            "turn_location_code":
                result.location_code
        }

    return intent_recognition_node
