from dataclasses import replace
from wms_agent.apps.warehouse.agent.planning.hypotheses import assess, verified_lines, Finding
from wms_agent.apps.warehouse.agent.state.observation import observations
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS


def test_cannot_render_forged_claim():
    results = dict(stock=dict(status="SUCCESS", active_hold=True))
    check = assess(observations(results))[0]
    assert "物料库存" in verified_lines((check,), results, LABELS)[0]
    assert not verified_lines((replace(check, sources=("holds",)),), results, LABELS)
    assert not verified_lines((replace(check, finding=Finding.ABSENT),), results, LABELS)
    assert not verified_lines((check,), {"stock":{"status":"FAILED"}}, LABELS)
