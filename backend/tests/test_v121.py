import pytest
from wms_agent.apps.warehouse.agent.planning.hypotheses import assess, Finding
from wms_agent.apps.warehouse.agent.state.observation import observations


@pytest.mark.parametrize("flag,expected", [(False, Finding.CONFLICT), (True, Finding.PRESENT),
                                           (None, Finding.PRESENT)])
def test_comparison(flag, expected):
    views = observations(dict(stock=dict(status="SUCCESS",active_hold=True,frozen=False),
                              holds=dict(status="SUCCESS" if flag is not None else "FAILED",active_hold=flag)))
    checks = assess(views)
    assert checks[0].finding == expected
    assert checks[1].finding == Finding.ABSENT
    assert ("holds" in checks[0].sources) == (flag is not None)
    assert assess({})[0].finding == Finding.UNKNOWN
