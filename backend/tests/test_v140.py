from unittest.mock import AsyncMock
from wms_agent.config import PLANNING
from wms_agent.observability.context import current
from wms_agent.apps.warehouse.agent.planning.budget import review_capacity, within_budget
from wms_agent.apps.warehouse.agent.planning.planner import infer
from wms_agent.apps.warehouse.agent.planning.contracts import Plan


async def test_credit_per_verified_round():
    row = dict(calls=PLANNING.max_model_calls, input=100, output=20, missing=0, tools=[])
    state = dict(draft={"analysis":True}, runtime_rounds=1, review_progress=True, tasks=["stock"])
    token = current.set(row)
    try:
        assert not within_budget() and review_capacity(state) == 1
        reader = AsyncMock(return_value=Plan(tasks=["stop"], analysis=False))
        assert await infer(reader, Plan, "", "", review=state)
        row["calls"] += 1
        assert not review_capacity(state)
        state["runtime_rounds"] += 1
        assert review_capacity(state) == 1
        row["calls"] += 1
        state["runtime_rounds"] += 1
        assert not review_capacity(state)
    finally:
        current.reset(token)


def test_safety_budgets_always_win():
    state = dict(draft={"analysis":True}, runtime_rounds=1, review_progress=True, tasks=["stock"])
    row = dict(calls=PLANNING.max_model_calls, input=100, output=20, missing=0)
    token = current.set(row)
    try:
        for patch in (dict(draft={}),dict(review_progress=False),dict(deadline=0),
                      dict(tasks=["x"]*PLANNING.max_tasks)):
            assert not review_capacity({**state, **patch})
        row["missing"] = 1
        assert not review_capacity(state)
        row.update(missing=0,input=PLANNING.max_known_tokens)
        assert not review_capacity(state)
    finally:
        current.reset(token)
