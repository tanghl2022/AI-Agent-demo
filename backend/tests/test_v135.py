from evaluations.skills135 import evaluate
from wms_agent.apps.warehouse.agent.planning.contracts import Plan


async def test_search_replay():
    rows = await evaluate()
    assert all(row["scoped"] and row["first"] == row["expected"] for row in rows)
    assert all(row["chosen"] is None for row in rows)


async def test_reject_unlisted_decision():
    async def forged(*args):
        return Plan(tasks=["write"], analysis=False)
    rows = await evaluate(forged)
    assert all(row["chosen"] == ([] if row["expected"] else None) for row in rows)
