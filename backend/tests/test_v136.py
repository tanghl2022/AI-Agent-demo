"""复核只从已绑定的原始能力中选读，动作次序由规划器决定。"""
import json
from types import SimpleNamespace as N
from unittest.mock import AsyncMock

import pytest

from wms_agent.apps.warehouse.agent.planning import replanning
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS, Plan
from wms_agent.apps.warehouse.agent.planning.investigation_guides import guide_for
from wms_agent.apps.warehouse.agent.state.observation import observations
from wms_agent.security.context import principal


def initial():
    return dict(text="请深入调查 MAT001 的出库问题，不要预先认定原因，逐一排除可能性",
                draft={"analysis": True}, analysis=True, fallback=False, labels=LABELS,
                tasks=["shipments"], results={"shipments":dict(status="SUCCESS", material_bound=True,
                    policy_scope=dict(matched=True, states=["库存不足"]))}, signals=[])


@pytest.mark.parametrize("order", [
    ("locations", "stock", "holds"), ("holds", "locations", "stock"),
])
async def test_three_steps_in_model_order(order):
    state = initial()
    planner = AsyncMock(side_effect=[Plan(tasks=[key], analysis=False) for key in order])
    inventory = N(locations=AsyncMock(return_value="PRIVATE"), stock_observation=AsyncMock(
        return_value=dict(status="SUCCESS", active_hold=True, frozen=False, answer="PRIVATE")))
    documents = AsyncMock(return_value=dict(success=True, data=dict(warehouse="W", total=1,
        rows=[dict(doc="PRIVATE", material="MAT001", lot="", state="HELD", planned=1, actual=0, evidence="")],
        summary="PRIVATE")))
    runtime = N(context=N(planner=planner, investigation=inventory, documents=documents, bindings={},
                          rag=None, devices=None))
    token = principal.set(dict(warehouse="W", permissions=["inventory:read"]))
    try:
        for key in order:
            state.update(await replanning.reconsider_evidence(state, runtime))
            assert state["tasks"][-1] == key
            assert state["review_progress"] == (key != order[-1])
        assert "PRIVATE" not in str(planner.await_args_list)
        assert list(json.loads(planner.await_args.args[-1])["可选"]) == [order[-1]]
        inventory.locations.assert_awaited_once_with("MAT001")
        assert documents.await_count == 1
    finally:
        principal.reset(token)


@pytest.mark.parametrize("restriction,expected", [
    ("不要查预占", {"locations","stock"}),
    ("不用查库位", {"stock","holds"}),
    ("不要查库存和预占", {"locations"}),
    ("只查订单", set()),
    ("不要再查其他信息", set()),
    ("不要查预占，也不要查库位", {"stock"}),
])
def test_local_exclusions(restriction, expected):
    state = initial()
    state["text"] += "，" + restriction
    guide = guide_for(state, observations(state["results"]), LABELS)
    assert set(guide.options) == expected


def test_non_triggering_evidence_can_lead_to_other_views():
    state = initial()
    state["results"] = {"locations": dict(status="SUCCESS", answer="PRIVATE")}
    def options():
        return guide_for(state, observations(state["results"]), {"stock":"库存"}).options
    assert set(options()) == {"stock"}
    state["results"]["locations"]["status"] = "FAILED"
    assert not options()
    state["results"]["locations"]["status"] = "SUCCESS"
    state["draft"] = {}
    assert not options()


@pytest.mark.parametrize("suffix,keys,allowed", [
    ("", ["locations", "stock"], True),
    ("", ["stock", "holds"], True),
    ("，只查库存", ["stock", "locations"], False),
    ("，如果缺货就查预占", ["stock", "holds"], False),
    ("，另查 MAT002", ["stock", "holds"], False),
    ("", ["stock", "warehouse"], False),
    ("", ["stock", "stock"], False),
])
async def test_one_objective_multiple_readers(suffix, keys, allowed):
    from wms_agent.apps.warehouse.agent.planning.planner import plan
    target = "调查 MAT001 拣货困难的原因"
    state = dict(text=target+suffix, targets=[target], draft=dict(analysis=True, tasks=keys))
    access = N(investigation=True, documents=True, devices=None, bindings={}, rag=None)
    token = principal.set(dict(warehouse="W", permissions=["inventory:read"]))
    try:
        result = await plan(state, N(context=access))
        assert result["tasks"] == (keys if allowed else [])
        if allowed:
            assert result["scopes"] == dict.fromkeys(keys, target)
    finally:
        principal.reset(token)


def test_independent_scopes_and_direction_filter():
    state = initial()
    scope = "今天仓库整体运营"
    state["text"] = scope + "，" + state["text"] + "，不要查出库单"
    state["results"]["warehouse"] = dict(status="SUCCESS", evidence=dict(source="WMS",
        flags=["has_inbound","has_outbound","today_shortage"]))
    def options():
        return guide_for(state, observations(state["results"]), LABELS).options
    assert "open_inbound" not in options()
    state["scopes"] = {"warehouse":scope}
    assert "open_inbound" in options() and "open_outbound" not in options()
    assert "stock" in options()


async def test_no_budget_no_model():
    from wms_agent.config import PLANNING
    state = initial()
    state["runtime_rounds"] = PLANNING.max_model_calls
    planner = AsyncMock()
    assert not (await replanning.reconsider_evidence(state, N(context=N(planner=planner))))["review_progress"]
    planner.assert_not_awaited()


def test_no_reopening_conditional_or_unauthorized_scope():
    from wms_agent.apps.warehouse.agent.capabilities.semantic import available
    state = initial()
    state["deferred"] = ["stock"]
    assert not guide_for(state, observations(state["results"]), LABELS)
    assert not available(state["text"], N(investigation=True, bindings={}),
                         {"warehouse":"W","permissions":[]})


def test_hypothesis_language_and_empty_conditional_result():
    state = initial()
    state["text"] += "，排除库存不足的可能性"
    assert "stock" in guide_for(state, observations(state["results"]), LABELS).options
    state["text"] = "调查 MAT001 的货位，如果发现异常就继续查"
    state["results"] = {"locations":{"status":"SUCCESS"}}
    assert not guide_for(state, observations(state["results"]), LABELS).options
