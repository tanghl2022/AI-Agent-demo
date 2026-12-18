"""用隔离读取器演练真实复核节点，验证负证据、停止及越界。"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from wms_agent.apps.warehouse.agent.planning import replanning
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS, Plan
from wms_agent.security.context import principal


@pytest.mark.parametrize("outcome", ["continue", "stop", "invalid", "failed", "truncated", "negative"])
async def test_review_cycle(monkeypatch, outcome):
    shortage = dict(status="SUCCESS", material_bound=True,
                    policy_scope=dict(matched=True, states=["库存不足"]))
    state = dict(text="追查 MAT001 的缺货原因", tasks=["shipments"], labels=LABELS,
                 results={"shipments": shortage}, analysis=True, fallback=False, signals=[])
    stock = dict(status="SUCCESS", active_hold=outcome != "negative", frozen=False, answer="PRIVATE")
    if outcome == "failed":
        stock["status"] = "FAILED"
    if outcome == "truncated":
        stock["policy_scope"] = dict(matched=True, truncated=True)
    read = AsyncMock(side_effect=[dict(results={"stock": stock}, signals=[]),
                                  dict(results={"holds": dict(status="SUCCESS")}, signals=[])])
    monkeypatch.setattr(replanning, "collect", read)
    second = {"stop": "stop", "invalid": "warehouse"}.get(outcome, "holds")
    planner = AsyncMock(side_effect=[Plan(tasks=[key], analysis=False) for key in ("stock", second)])
    runtime = SimpleNamespace(context=SimpleNamespace(planner=planner, documents=True,
                                                      investigation=True, bindings={}))
    token = principal.set({"warehouse": "W"})
    try:
        state.update(await replanning.reconsider_evidence(state, runtime))
        if outcome in ("failed", "truncated", "negative"):
            assert not state["review_progress"] and planner.await_count == 1
            return
        assert state["review_progress"]
        state.update(await replanning.reconsider_evidence(state, runtime))
        assert "库存汇总核验" in planner.await_args_list[0].args[1]
        assert "库存汇总核验" not in planner.await_args.args[1]
        assert "预占明细核验" in planner.await_args.args[1]
        context = json.loads(planner.await_args.args[-1])
        assert context["已核验"]["stock"] == {"预占": True, "冻结": False}
        assert context["原目标"] == [LABELS["shipments"]]
        assert list(context["可选"]) == ["holds"]
        assert "PRIVATE" not in str(planner.await_args_list)
        assert read.await_count == (2 if outcome == "continue" else 1)
        assert not state["review_progress"]
    finally:
        principal.reset(token)
