from wms_agent.apps.warehouse.agent.state.agent_state import AgentState
from uuid import uuid4
import logging
from pydantic import ValidationError
from wms_agent.apps.warehouse.models.request_context import RequestContext

from wms_agent.apps.warehouse.agent.events.event_context import (
    get_event_publisher
)

from wms_agent.apps.warehouse.agent.events.event_types import (
    AgentEventType
)


async def validate_agent_parameters(
    state: AgentState
) -> dict:
    """
    LangGraph参数校验Node。
    """

    result = _do_validate(
        state
    )

    publisher = get_event_publisher()

    if publisher:

        await publisher.publish(
            AgentEventType.PARAMETER_VALIDATION,
            node="validate_parameters",
            status=result.get(
                "status"
            ),
            data={
                "intent":
                    state.get(
                        "intent"
                    ),

                "missingParameters":
                    result.get(
                        "missing_parameters",
                        []
                    )
            }
        )

    return result


def _do_validate(
    state: AgentState
) -> dict:

    intent = state.get(
        "intent"
    )

    material_code = state.get(
        "material_code"
    )

    quantity = state.get(
        "quantity"
    )

    # ========================================
    # QUERY_STOCK
    # ========================================

    from ...read_intent import READ_INTENTS
    if intent in READ_INTENTS:
        return _success()

    if intent == "CANCEL":
        message = "已取消本轮参数补充。" if state.get("pending_intent") else "当前没有待补充的请求。"
        return {"status": "CANCELLED", "answer": message + "已提交的审批和业务操作不受影响。",
                "pending_intent": None, "missing_parameters": [], "material_code": None,
                "quantity": None, "location_code": None, "turn_material_code": None,
                "turn_quantity": None, "turn_location_code": None}

    if intent == "QUERY_STOCK":

        if not material_code:

            return {
                "status":
                    "CLARIFICATION_REQUIRED",

                "answer":
                    "请告诉我需要查询库存的物料编码。",

                "pending_intent":
                    "QUERY_STOCK",

                "missing_parameters":
                    ["material_code"]
            }

        return _success()

    # ========================================
    # QUERY_LOCATION
    # ========================================

    if intent == "QUERY_LOCATION":

        if not material_code:

            return {
                "status":
                    "CLARIFICATION_REQUIRED",

                "answer":
                    "请告诉我需要查询库位的物料编码。",

                "pending_intent":
                    "QUERY_LOCATION",

                "missing_parameters":
                    ["material_code"]
            }

        return _success()

    # ========================================
    # FREEZE_INVENTORY
    # ========================================

    if intent == "FREEZE_INVENTORY":

        missing = []

        if not material_code:
            missing.append(
                "material_code"
            )

        if quantity is None:
            missing.append(
                "quantity"
            )

        if (
            quantity is not None
            and quantity <= 0
        ):

            return {
                "status":
                    "CLARIFICATION_REQUIRED",

                "answer":
                    "冻结数量必须大于0，请重新输入。",

                "quantity":
                    None,

                "pending_intent":
                    "FREEZE_INVENTORY",

                "missing_parameters":
                    ["quantity"]
            }

        if missing:

            if missing == [
                "quantity"
            ]:

                answer = (
                    f"你希望冻结 "
                    f"{material_code} "
                    f"多少数量？"
                )

            elif missing == [
                "material_code"
            ]:

                answer = (
                    "请告诉我需要冻结库存的物料编码。"
                )

            else:

                answer = (
                    "请告诉我需要冻结的物料编码和数量。"
                )

            return {
                "status":
                    "CLARIFICATION_REQUIRED",

                "answer":
                    answer,

                "pending_intent":
                    "FREEZE_INVENTORY",

                "missing_parameters":
                    missing
            }

        return _success()


    if intent == "INVENTORY_ANALYSIS":
        material = material_code.strip() if isinstance(material_code, str) else ""
        if not material or len(material) > 64:
            return {
                "status": "CLARIFICATION_REQUIRED",
                "answer": "请提供需要分析的物料编码（1–64 个字符）。",
                "pending_intent": "INVENTORY_ANALYSIS",
                "missing_parameters": ["material_code"],
                "analysis_result": None,
            }
        try:
            context = RequestContext.model_validate(state.get("request_context"))
        except ValidationError:
            return _context_required(["request_context"], "请恢复已认证的用户和租户会话后继续分析。")
        if not context.warehouse_id:
            return _context_required(["warehouse_id"], "请选择需要分析的仓库，完成权限校验后继续。")
        return {**_success(), "material_code": material}

    return {
        "status":
            "UNKNOWN",

        "answer":
            "当前请求无法识别。",

        "pending_intent":
            None,

        "missing_parameters":
            []
    }


def _success() -> dict:

    return {
        "status":
            "RUNNING",

        "answer":
            "",

        "pending_intent":
            None,

        "missing_parameters":
            []
    }


def _context_required(missing: list[str], answer: str) -> dict:
    # 图的补问状态与分析失败状态分离，阻止路由到任何查询节点。
    trace_id = str(uuid4())
    logging.getLogger(__name__).warning("CONTEXT_REQUIRED traceId=%s", trace_id)
    return {
        "status": "CLARIFICATION_REQUIRED", "answer": answer,
        "pending_intent": "INVENTORY_ANALYSIS", "missing_parameters": missing,
        "analysis_result": {"status": "FAILED", "evidences": [],
                            "error": {"code": "CONTEXT_REQUIRED", "traceId": trace_id}},
    }
