import pytest
from evaluations.load import exercise


@pytest.mark.parametrize("failure",[False,True])
async def test_parallel_isolation(failure):
    result=await exercise(5,failure,12)
    assert result["failed"]==0 and result["reads"]==24
