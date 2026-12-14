import pytest
from evaluations.judge import evaluate, Verdict


@pytest.mark.asyncio
async def test_judge_regression():
    class Judge:
        async def ainvoke(self, messages):
            return Verdict(relevant=False, reason="irrelevant")
    base = await evaluate("old")
    assert base["passed"]
    run = await evaluate("new", Judge(), base, sample=1)
    assert not run["passed"] and len(run["regressions"]) == 1
