from typing import Any

from wms_agent.apps.warehouse.agent.events.event_context import get_event_publisher
from wms_agent.apps.warehouse.agent.events.event_types import AgentEventType
from wms_agent.apps.warehouse.agent.state.agent_intent import (
    IntentResult,
)

from wms_agent.apps.warehouse.agent.state.agent_state import (
    AgentState,
)


INTENT_DEFINITIONS = """
当前支持：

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

物料风险等级、可用占比、给定需求和到货数量的缺口试算均属 INVENTORY_ANALYSIS。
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
UNKNOWN
无法识别。
""".strip()


INTENT_RECOGNITION_SYSTEM_PROMPT = """
你是WMS仓储管理系统的业务意图识别器。

{intent_definitions}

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

7. action 必须明确返回：
- NEW_REQUEST：独立的新任务、任务切换或无法确认与待办有关。即使意图相同，
  明确提出一个新的操作也属于 NEW_REQUEST。
- SUPPLEMENT：明确补充当前待办，例如追问冻结数量后回答“30个”。
- CORRECTION：明确纠正当前待办，例如“不是MAT001，是MAT002”。
补充或纠正时，intent 必须等于 pending_intent；无待办时使用 NEW_REQUEST。
“先别冻结，查一下库存”属于 QUERY_STOCK + NEW_REQUEST。

8. confidence必须在0到1之间。
""".strip().format(intent_definitions=INTENT_DEFINITIONS)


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

        result: IntentResult = (
            await structured_model.ainvoke(
                [
                    (
                        "system",
                        INTENT_RECOGNITION_SYSTEM_PROMPT
                    ),
                    (
                        "system",
                        runtime_context
                    ),
                    (
                        "human",
                        user_message
                    )
                ]
            )
        )

        # ========================================
        # 2. 意图识别完成
        # ========================================

        if publisher:
            await publisher.publish(
                AgentEventType.INTENT_RESULT,
                node="intent_recognition",
                status="SUCCESS",
                data={
                    "intent":
                        result.intent.value,

                    "action": result.action.value,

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

        return {
            "turn_action": result.action.value,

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
