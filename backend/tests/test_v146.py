from types import SimpleNamespace as N
from wms_agent.apps.warehouse.agent.planning.hypotheses import prediction_groups, verify_predictions


def test_competing_predictions_use_same_evidence():
    key = "open_outbound"
    plan = N(predictions=["open_outbound.有今日未完成出库=是"],
             alternative=["open_outbound.有今日未完成出库=否"])
    groups = prediction_groups(plan, [key])
    assert len(groups) == 2
    results = {key:dict(status="SUCCESS",backlog=False,policy_scope=dict(matched=False))}
    labels = {key:"今日未完成出库"}
    first, second = verify_predictions(groups, results, labels)
    assert "存在反证" in first and "符合预测" in second
    results[key]["status"] = "FAILED"
    assert all("证据不足" in line for line in verify_predictions(groups, results, labels))


def test_unrelated_alternative_does_not_compete():
    plan = N(predictions=["stock.有预占=是"], alternative=["stock.有冻结=否"])
    assert len(prediction_groups(plan, ["stock"])) == 1
