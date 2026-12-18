from wms_agent.apps.warehouse.agent.planning.evidence_gaps import gaps


def test_missing_is_not_absence():
    assert gaps({"stock": {"status": "FAILED"}}, ["stock"]) == ["物料库存未取得完整匹配证据"]
    assert not gaps({"stock": {"status": "SUCCESS", "active_hold": False}})
    assert gaps({}, ["write", "holds"]) == ["可核查物料预占明细"]


def test_history_cannot_be_inferred():
    data = dict(status="SUCCESS", material_bound=True,
                policy_scope=dict(matched=True, states=["库存不足"]))
    assert "缺货时点" in gaps({"shipments": data})[0]
    data["policy_scope"]["truncated"] = True
    assert "缺货时点" not in str(gaps({"shipments": data}))
