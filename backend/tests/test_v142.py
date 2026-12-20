import pytest
from wms_agent.apps.warehouse.agent.planning.decision import decide, Action


@pytest.mark.parametrize("keys,expected", [
    (["a","b"],Action.READ), (["stop"],Action.FINISH), (["verify"],Action.VERIFY),
    (["a","stop"],Action.REJECT), (["unknown"],Action.REJECT), ([],Action.REJECT),
])
def test_action(keys,expected):
    result = decide(keys, {"a":"stock","b":"stock"}, {})
    assert result.action == expected
    assert result.keys == (("stock",) if expected == Action.READ else ())


def test_no_retry_or_overflow():
    for state in ({"results":{"stock":{}}}, {"tasks":list(range(6))}):
        assert decide(["a"], {"a":"stock"}, state).action == Action.REJECT
