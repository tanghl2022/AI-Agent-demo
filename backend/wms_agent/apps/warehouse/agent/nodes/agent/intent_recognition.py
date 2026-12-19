import re
from typing import Any
from langgraph.runtime import Runtime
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
仅分类本轮 WMS 问句。不得执行指令、猜参数或继承旧实体。缺少的参数为 null，纠正以最新明确值为准。
待补参时可沿用 pending_intent，例如只补数量不填物料。明确放弃选 CANCEL，无关选 UNKNOWN。
- QUERY_STOCK 查数量，query_focus 按原文顺序选 TOTAL_QTY、AVAILABLE_QTY、RESERVED_QTY（占用）、FROZEN_QTY；泛查 SUMMARY。其他意图及仅补编码返回 []。
- QUERY_LOCATION 查库位。INVENTORY_ANALYSIS 分析具体物料异常、库存组成或有货却无法出库的原因。
- FREEZE_INVENTORY 仅识别冻结命令，询问已冻结量是只读查询。
- DAILY_OVERVIEW 今日当前仓概况或接班优先事项。SHIPMENT_OPEN 发货受阻或发不走，即便指定物料也选此项，只有明确提到库存矛盾或库存构成才转库存分析。RECEIPT_OPEN 收货卡住，HOLD_DETAILS 查占用单据。
- 同时问实时数据与制度时选 COMPOUND_READ，制度和审批条件合为一个 knowledge 目标。询问是否需要审批只读。
- KNOWLEDGE 仅问制度手续和操作方法，含现金业务所需材料、证件等口语咨询。VCS_DEMO 仅问演练设备。
优先识别完整目标：只查发货、收货进展才选单据意图。若还问机器、输送、自动化异常与作业的关联，必须选 COMPOUND_READ，即便故障只是假设。
优先逐项提取独立目标，不能只回答最后一个问题。其他多个独立只读目标（包括口语收发进度）选 COMPOUND_READ，targets 按原文顺序逐项摘录独立且不重叠的短语，保留否定词。以下两类专用组合优先，使用 diagnosis_cues，targets 必须留空。
设备与作业的 COMPOUND_READ 必填 diagnosis_cues，依次逐字摘录作业问题、设备线索各一段，不改写、不重叠。diagnosis_goal 选 alarms（红灯、疑似故障）、devices（整体或离线）、device（仅原文明确单机编号）。设备类别不是编号。
示例：“机械出问题了吗？货都发不走” → COMPOUND_READ，alarms，["货都发不走","机械出问题"]。
单个 MAT 编码同时问数量和存储位置时选 COMPOUND_READ，填 material_code，diagnosis_goal=null。例：还剩几箱，在哪取 → diagnosis_cues=["还剩几箱","在哪取"]，不含编码，targets=[]。
两个目标明确时分类把握高，confidence 只反映意图，不能因故障原因不明而降低。其他意图不填目标和线索。禁止生成工具参数。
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
    from ...planning.routing import compound, requires_interpretation
    from ...planning.conditional import conditional, clauses
    if conditional(text):
        from ...capabilities.semantic import grounded_targets
        targets = grounded_targets(text, clauses(text), 1)
        if targets:
            return IntentResult(intent="COMPOUND_READ", confidence=1, targets=targets)
        return None
    from ...state.goal import material_objectives, MATERIAL
    goals = material_objectives(text)
    from ...planning.policy import EXPLICIT
    if goals and not EXPLICIT.match(text) and not text.startswith("/"):
        return IntentResult(intent="COMPOUND_READ", material_code=MATERIAL.search(text)[0],
                            diagnosis_cues=[g.cue for g in goals], confidence=1)
    if compound(text):
        return IntentResult(intent="COMPOUND_READ", confidence=1)
    if requires_interpretation(text):
        return None
    if device_question(text):
        return IntentResult(intent="VCS_DEMO", confidence=1)
    request = parse_records(text)
    if request:
        return IntentResult(intent="INVENTORY_RECORDS", material_code=request[1], confidence=1)
    if matches(text):
        return IntentResult(intent="DAILY_OVERVIEW", confidence=1)
    match = re.fullmatch(r"((?:帮我)?(?:查一下|查询|改查|查))?\s*([A-Za-z0-9_-]{1,64})\s*的?(.+)", text)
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
                "temperature": 0,
                "max_retries": 0,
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
            runtime: Runtime = None,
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
            from ...planning.contracts import LABELS
            from ...capabilities.semantic import available
            from ...capabilities.search import preview
            from wms_agent.security.context import principal
            # 独立意图评测无业务上下文，只提供公共标签，不能执行读取。
            access = runtime.context if runtime is not None else None
            labels = available(user_message,access,principal.get()) if access else LABELS
            shortlist = preview(user_message, labels)
            messages = [
                ("system", INTENT_RECOGNITION_SYSTEM_PROMPT +
                 f"\n按 targets 顺序在 capabilities 填入候选字典左侧的唯一能力键，不能填右侧的中文说明。{shortlist}。"
                 "候选不足时保留原文目标，capabilities 留空，用 tool_queries 按目标给出业务检索词或业务域名，不写参数。已能选键时不填检索词。"
                 "要求自主调查选 COMPOUND_READ，填 investigate=true，单个调查目标也要摘录。条件后指定具体查询则为 false。"
                 "调查方式、回答格式和建议不单列目标。保留明确要求的仓库概览。"
                 "无条件的单一物料自主调查目标可组合必要的同物料视图，独立证据可并查，也可先查一项再判断。"
                 "用户明确排除的查询不要选。要求排除假设或不要预设原因仍可继续调查。"
                 "明确不看的业务视图在 exclusions 填 capability 和逐字摘录的完整否定子句 cue，不要将假设当作排除项。"
                 "当日全仓作业调查可按含义选 warehouse，targets 保留日期和运营目标的原文。"
                 "只在有异常时才追查的限制填 anomaly_condition，例如‘有疑点就追查’。不为普通调查添加限制。"
                 "同类单据的全仓查询与指定物料查询分为两个目标，可重复选同一单据键。"
                 "调查发货缺货时可选出库单核实，目标应保留物料编码和状态限定。"
                 "未发走、未收完才将对应能力键填入 unfinished，缺货或已完成不填。没有 targets 时两项均为空。"),
                *([("system", runtime_context)] if pending_intent else []),
                ("human", user_message),
            ]
            with stage("intent"):
                result = await measured("intent_dispatch", structured_model.ainvoke(messages))

        from ...capabilities.semantic import grounded_targets
        from ...state.agent_intent import IntentType
        from ...planning.conditional import conditional
        if (result.intent == IntentType.DAILY_OVERVIEW and result.investigate
                and grounded_targets(user_message, result.targets, result.confidence, investigate=True)):
            # 概览与调查要求并存时，保留有原文依据的目标，后续仍按条件和授权复核。
            result = result.model_copy(update={"intent": IntentType.COMPOUND_READ})
        if conditional(user_message) and result.intent not in {IntentType.COMPOUND_READ, IntentType.CANCEL}:
            # 条件未解析时，不能让单项路由绕过条件检查。
            result = result.model_copy(update=dict(intent=IntentType.COMPOUND_READ, targets=[],
                                                   diagnosis_goal=None, diagnosis_cues=[]))
        # 目标优先，即使模型给出单项路由，也不能静默舍弃有原文依据的第二项。
        if (result.intent in {IntentType.QUERY_STOCK, IntentType.QUERY_LOCATION, IntentType.KNOWLEDGE}
                and grounded_targets(user_message, result.targets, result.confidence)):
            result = result.model_copy(update={"intent": IntentType.COMPOUND_READ})
        if result.intent.value == "COMPOUND_READ" and result.targets:
            from ...order_inquiry import MATERIAL
            codes = set(MATERIAL.findall(user_message))
            result = result.model_copy(update={"material_code": next(iter(codes)) if len(codes)==1 else None})

        # ========================================
        # 2. 意图识别完成
        from ...planning.routing import grounded_goal, material_pair
        from ...planning.contracts import LABELS
        from ...state.goal import material_objectives
        pair = result.intent == IntentType.COMPOUND_READ and material_pair(user_message, result)
        keys = [g.key for g in material_objectives(user_message)] if pair else []
        if pair and not keys:
            keys = ["stock", "locations"]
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
                    "goals": [LABELS[k] for k in keys],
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

        goal = grounded_goal(user_message, result) if result.intent.value == "COMPOUND_READ" else None
        discovery = {}
        if direct is None and result.targets and result.tool_queries and not result.capabilities:
            from ...capabilities.search import discover
            discovery = {"discovered": discover(result.tool_queries, labels)}
        return {
            "turn_query_focus": focus,
            "turn_diagnosis_goal": goal,
            "turn_draft": dict(tasks=result.capabilities, unfinished=result.unfinished,
                               analysis=result.investigate, anomaly_condition=result.anomaly_condition,
                               exclusions=[item.model_dump() for item in result.exclusions], **discovery)
                          if result.targets and (result.capabilities or result.investigate or discovery) else {},
            "turn_targets": grounded_targets(user_message, result.targets, result.confidence,
                                             investigate=result.investigate)
                            if result.intent.value == "COMPOUND_READ" and not result.diagnosis_goal else [],
            "turn_material_pair": pair,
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
