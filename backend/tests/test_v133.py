from wms_agent.apps.warehouse.agent.planning.hypotheses import compare, competing_lines, Finding


def test_competing_and_conflict():
    rows = dict(stock=dict(status="SUCCESS", active_hold=True, frozen=True))
    assert "尚不能区分" in competing_lines(rows)[0]
    rows["holds"] = dict(status="SUCCESS", active_hold=False)
    assert "冲突" in competing_lines(rows)[0]


def test_failed_is_not_disproof():
    rows = dict(open_outbound=dict(status="FAILED", backlog=False))
    assert list(compare(rows).values()) == [Finding.UNKNOWN]
    assert not competing_lines(rows)
    rows["open_outbound"]["status"] = "SUCCESS"
    assert "不支持" in competing_lines(rows)[0]
