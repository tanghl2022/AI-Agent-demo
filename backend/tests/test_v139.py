from types import SimpleNamespace as N
import pytest
from wms_agent.apps.warehouse.agent.planning.hypotheses import forecast_contract, bind_predictions, verify_predictions
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS


@pytest.mark.parametrize("value,expected", [(True,"存在反证"), (False,"符合预测"), (None,"证据不足")])
def test_combined_hypothesis(value, expected):
    schema = forecast_contract({"stock":"库存"}, {"stock":N(action="stock")})
    plan = schema(tasks=["stock"], analysis=False, predictions=["stock.有预占=是","stock.有冻结=否"])
    group = bind_predictions(plan, ["stock"])
    data = dict(stock=dict(status="SUCCESS", active_hold=True, frozen=value))
    assert expected in verify_predictions([group], data, LABELS)[0]
    data["stock"]["status"] = "FAILED"
    assert "证据不足" in verify_predictions([group], data, LABELS)[0]
    assert not verify_predictions([("任意模型结论",)], data, LABELS)
    assert not bind_predictions(plan, ["holds"])


def test_reject_contradictory_or_unbound_prediction():
    assert not bind_predictions(N(predictions=["stock.有预占=是","stock.有预占=否"]), ["stock"])
    with pytest.raises(ValueError):
        forecast_contract({"stock":"库存"},{"stock":N(action="stock")})(
            tasks=["stock"],analysis=False,predictions=["holds.有预占=否"])
