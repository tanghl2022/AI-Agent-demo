import pytest
from wms_agent.apps.warehouse.agent.planning.investigation_guides import guide_for
from wms_agent.apps.warehouse.agent.planning.routing import omitted
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS


def test_semantic_scope_and_negative():
    cue = "今天仓里收发进展如何"
    state = dict(text=cue+"，发货那边先放一放", scopes={"warehouse":cue},
                 draft=dict(analysis=True, exclusions=[dict(cue="发货那边先放一放", capability="shipments")]),
                 results={"warehouse":dict(status="SUCCESS", evidence=dict(source="WMS",
                      flags=["has_outbound","has_inbound"]))})
    assert list(guide_for(state, {}, LABELS).options) == ["open_inbound"]
    state["scopes"] = {}
    assert guide_for(state, {}, LABELS) is None


@pytest.mark.parametrize("key,quote", [("stock","不存在的原文"), ("fake","暂时略过")])
def test_unbound_exclusion_is_not_applied(key,quote):
    with pytest.raises(ValueError):
        omitted(dict(text="暂时略过",draft=dict(exclusions=[dict(cue=quote,capability=key)])))


def test_rule_denial_cannot_be_undone():
    state = dict(text="不要查预占，库位先放一放",draft=dict(
        exclusions=[dict(cue="库位先放一放",capability="locations")]))
    assert omitted(state) == {"locations","holds"}


def test_semantic_anomaly_only_cannot_expand_scope():
    cue = "今天仓里收发进展如何"
    condition = "有疑点就追查"
    state = dict(text=cue+"，"+condition, scopes={"warehouse":cue},
                 draft=dict(analysis=True, anomaly_condition=condition),
                 results={"warehouse":dict(status="SUCCESS", evidence=dict(source="WMS",
                      flags=["has_outbound"]))})
    assert not guide_for(state, {}, LABELS).options
    state["results"]["warehouse"]["evidence"]["flags"].append("today_shortage")
    assert list(guide_for(state, {}, LABELS).options) == ["open_outbound"]


from warehouse_chat import chat


@pytest.mark.parametrize("mode", ["neutral", "gated", "restricted", "unbound"])
async def test_turn_through_graph(chat, mode):
    """只替换模型与业务端口，验证前提原文从意图到复核的传递。"""
    from datetime import date
    from unittest.mock import AsyncMock
    from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
    from wms_agent.apps.warehouse.agent.planning.contracts import Plan
    ask, agent, model = chat
    cue = "今天仓里收发进展如何"
    suffix = {"neutral":"", "gated":"有疑点就追查", "restricted":"发货那边先放一放", "unbound":"先看情况"}[mode]
    model.ainvoke.return_value = IntentResult(
        intent="COMPOUND_READ", confidence=1, investigate=True, targets=[cue], capabilities=["warehouse"],
        exclusions=[dict(cue=suffix, capability="shipments")] if mode=="restricted" else [],
        anomaly_condition="有疑点就追查" if mode in ("gated","unbound") else None)
    agent.planner = AsyncMock(return_value=Plan(tasks=["open_outbound"], analysis=False))
    reads = []

    async def document(kind, filters):
        if filters.get("from") and filters.get("state") == "UNFINISHED":
            reads.append(kind)
        row = dict(material="MAT001", doc="X", state="OPEN", lot="", planned=1, actual=0, evidence="")
        rows = [row] if kind == "shipments" and filters.get("state") != "SHORT" else []
        return dict(success=True, data=dict(warehouse="W",day=str(date.today()),total=len(rows),rows=rows,summary=""))

    agent.documents.side_effect = document
    reply = await ask(cue+"？请自主调查。"+suffix)
    assert reads == (["shipments"] if mode=="neutral" else [])
    if mode=="unbound":
        agent.documents.assert_not_awaited()
        assert reply["status"] == "CLARIFICATION_REQUIRED"
    else:
        assert reply["status"] == "SUCCESS"
