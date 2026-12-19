import pytest
from wms_agent.apps.warehouse.agent.planning.investigation_guides import operations_guide
from wms_agent.apps.warehouse.models.diagnosis import TODAY_RECEIPTS


@pytest.mark.parametrize("flag,action", [("has_outbound","open_outbound"),(TODAY_RECEIPTS,"open_inbound")])
def test_activity_is_not_a_risk(flag, action):
    result = dict(status="SUCCESS", evidence=dict(source="WMS",flags=[flag]))
    state = dict(text="今天仓库全面调查", draft={"analysis":True}, results={"warehouse":result})
    catalog = {"shipments":"出库","receipts":"入库"}
    guide = operations_guide(state, catalog)
    assert list(guide.options) == [action] and "未确认异常" in str(guide.facts)
    assert not operations_guide(state, {}).options
    state["text"] += "，如果有异常就深入追查"
    assert not operations_guide(state, catalog).options
    result["evidence"]["source"] = "DEMO"
    assert operations_guide(state, catalog) is None
