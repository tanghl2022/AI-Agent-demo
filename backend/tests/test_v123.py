from wms_agent.apps.warehouse.agent.planning.replanning import review_context
from wms_agent.apps.warehouse.agent.state.observation import observations
from wms_agent.apps.warehouse.agent.capabilities.catalog import describe


def test_compact_projection():
    views = observations(dict(shipments=dict(status="SUCCESS", material_bound=True,
                       policy_scope=dict(matched=True, states=["库存不足"])),
                       stock=dict(status="SUCCESS", active_hold=True, frozen=True, answer="PRIVATE"),
                       receipts=dict(status="FAILED")))
    labels = {"holds": "物料预占明细"}
    old = f"状态 { {k:v.summary() for k,v in views.items() if v.triggers} }，可选 {describe(labels)}"
    compact = review_context(views, labels)
    assert len(compact) < len(old)
    assert all(k in compact for k in ("库存不足", "stock", "holds", "物料预占明细"))
    assert all(k not in compact for k in ("PRIVATE", "frozen", "active_hold", "receipts"))
