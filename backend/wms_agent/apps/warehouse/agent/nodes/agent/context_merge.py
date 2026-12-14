from wms_agent.apps.warehouse.agent.state.agent_intent import TurnAction
from wms_agent.apps.warehouse.agent.state.agent_state import AgentState


def merge_agent_context(state: AgentState) -> dict:
    """仅对明确补充或纠正同一待办的请求继承历史参数。"""
    intent = state.get("turn_intent") or "UNKNOWN"
    pending_intent = state.get("pending_intent")
    inherit = (
        intent != "UNKNOWN"
        and intent == pending_intent
        and state.get("turn_action") in (TurnAction.SUPPLEMENT, TurnAction.CORRECTION)
    )

    result = {
        "intent": intent,
        "confidence": state.get("turn_confidence"),
        "previous_user_message": state.get("user_message"),
    }
    for field in ("material_code", "quantity", "location_code"):
        value = state.get(f"turn_{field}")
        result[field] = state.get(field) if value is None and inherit else value
    return result
