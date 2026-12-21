import pytest
from wms_mcp.tools.advice import valid_job_filters


@pytest.mark.parametrize("filters", [{}, {"doc": ""}, {"jobId": "x"}, {"doc": "A", "q": "B"}, {"warehouse": "WH"}])
def test_invalid_job_scope(filters):
    assert not valid_job_filters(filters)


def test_valid_scope():
    assert valid_job_filters({"q": "box"})
    assert valid_job_filters({"doc": "A"})
    assert valid_job_filters({"jobId": "22905b21-847d-4d6a-9112-4c05fd70c585"})
