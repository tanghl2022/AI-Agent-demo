from wms_agent.apps.warehouse.agent.state.observation import observations


def test_local_projection():
    data = dict(status="SUCCESS", active_hold=True, material_bound=True, answer="PRIVATE",
                policy_scope=dict(matched=True, states=["库存不足"], truncated=True))
    evidence = observations({"a":data,"b":dict(data,status="FAILED"),
                             "c":dict(data,policy_scope={"matched":False})})
    assert evidence["a"].active_hold and not evidence["a"].complete
    assert evidence["b"].active_hold is None and not evidence["b"].complete
    assert not evidence["c"].complete
    assert "PRIVATE" not in str(evidence)
    assert "active_hold" not in str(evidence["a"].summary())
