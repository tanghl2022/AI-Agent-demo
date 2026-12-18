import pytest
from evaluations.generalization124 import investigate, retrieval
from wms_agent.apps.warehouse.agent.planning.contracts import Plan


async def test_mixed_material_scope():
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    from evaluations.generalization124 import multi_goal
    from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
    model = SimpleNamespace(with_structured_output=lambda *a, **kw: SimpleNamespace(
        ainvoke=AsyncMock(return_value=IntentResult(intent="COMPOUND_READ", confidence=1,
            targets=["没收齐的有哪些","哪些货还没发走","MAT900 又被谁占着"],
            capabilities=["receipts","shipments","holds"], unfinished=["receipts","shipments"]))))
    row = await multi_goal(model, None)
    assert row["passed"], row


def test_retained_candidates():
    report = retrieval()
    assert not report["missing"], report


@pytest.mark.parametrize("case", ["occupied", "empty", "conflict", "truncated"])
async def test_bounded_investigation(case):
    async def planner(schema, prompt, question):
        if "stop" not in prompt:
            return Plan(tasks=["shipments"], analysis=True)
        return Plan(tasks=["holds" if "stock" in question.split("可选")[0] else "stock"], analysis=False)

    row = await investigate(case, planner)
    assert row["passed"], row
