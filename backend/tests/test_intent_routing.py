import pytest

from wms_agent.apps.warehouse.agent.graph.routers import route_agent_request
from wms_agent.apps.warehouse.agent.nodes.agent.context_merge import merge_agent_context
from wms_agent.apps.warehouse.agent.nodes.agent.parameter_validation import validate_agent_parameters


@pytest.mark.parametrize(
    "turn_intent, action, material, quantity, expected_material, expected_route",
    [
        ("FREEZE_INVENTORY", "SUPPLEMENT", None, 30, "MAT001", "freeze_inventory"),
        ("FREEZE_INVENTORY", "CORRECTION", "MAT002", 30, "MAT002", "freeze_inventory"),
        ("QUERY_STOCK", "NEW_REQUEST", "MAT002", None, "MAT002", "query_stock"),
        ("FREEZE_INVENTORY", "NEW_REQUEST", None, 30, None, "clarification"),
        ("QUERY_STOCK", "SUPPLEMENT", None, None, None, "clarification"),
        ("UNKNOWN", "NEW_REQUEST", None, 30, None, "unknown"),
    ],
)
async def test_pending_freeze_routes_by_turn_action(
    turn_intent, action, material, quantity, expected_material, expected_route,
):
    state = {
        "pending_intent": "FREEZE_INVENTORY",
        "intent": "FREEZE_INVENTORY",
        "material_code": "MAT001",
        "location_code": "LOC001",
        "turn_intent": turn_intent,
        "turn_action": action,
        "turn_material_code": material,
        "turn_quantity": quantity,
    }
    merged = merge_agent_context(state)
    assert merged["material_code"] == expected_material
    assert merged["location_code"] == (
        "LOC001" if expected_route == "freeze_inventory" else None
    )
    validated = await validate_agent_parameters({**state, **merged})
    assert route_agent_request({**state, **merged, **validated}) == expected_route
