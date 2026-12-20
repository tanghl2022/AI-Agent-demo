from types import SimpleNamespace as N
from datetime import date
from unittest.mock import AsyncMock
import pytest
from wms_agent.apps.warehouse.agent.planning.replanning import reconsider_evidence
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS, Plan
from wms_agent.security.context import principal


@pytest.mark.parametrize("error,recover", [(503,True),(504,True),(403,False),(400,False)])
async def test_recover_only_independent_direction(error,recover):
    state = dict(text="今天仓库全面调查",analysis=True,draft={"analysis":True},fallback=False,
        tasks=["warehouse"], labels=LABELS,signals=[],results={"warehouse":dict(status="SUCCESS",
        evidence=dict(source="WMS",flags=["has_outbound","today_shortage","has_inbound"]))})
    planner=AsyncMock(side_effect=[Plan(tasks=[key],analysis=False) for key in ("open_outbound","open_inbound")])
    documents=AsyncMock(side_effect=[dict(success=False,status=error),dict(success=True,
        data=dict(warehouse="W",day=str(date.today()),total=0,rows=[],summary=""))])
    runtime=N(context=N(planner=planner,documents=documents,bindings={},devices=None,rag=None,investigation=None))
    token=principal.set({"warehouse":"W","permissions":["inventory:read"]})
    try:
        state.update(await reconsider_evidence(state,runtime))
        assert state["review_progress"] is recover
        if recover:
            state.update(await reconsider_evidence(state,runtime))
            assert "恢复约束" in planner.await_args.args[-1]
            assert state["results"]["open_inbound"]["backlog"] is False
            assert not state["review_progress"]
        assert state["results"]["open_outbound"]["status"]=="FAILED"
        assert [c.args[0] for c in documents.await_args_list]==(["shipments","receipts"] if recover else ["shipments"])
    finally:
        principal.reset(token)
