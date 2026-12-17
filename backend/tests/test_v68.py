from unittest.mock import AsyncMock
from types import SimpleNamespace as N
import pytest
from wms_agent.apps.warehouse.agent.planning.contracts import Work
from wms_agent.apps.warehouse.agent.planning.synthesis import verify
from wms_agent.apps.warehouse.workflows.cross_domain_diagnosis.graph import build_diagnosis
from wms_agent.apps.warehouse.subagents.warehouse_operation.agent import WarehouseOperationSubAgent
from wms_agent.security.context import principal


@pytest.mark.parametrize("next_action,count", [("open_inbound",2),("none",1),("open_outbound",1)])
async def test_replan(monkeypatch,next_action,count):
    async def collect(state):
        return dict(results={"warehouse":dict(status="SUCCESS",evidence=dict(
            source="WMS",flags=["has_inbound","has_outbound"])), "devices":dict(status="SUCCESS")})
    read = AsyncMock(return_value=dict(status="SUCCESS",backlog=False))
    monkeypatch.setattr(WarehouseOperationSubAgent,"investigate",read)
    model=AsyncMock(side_effect=[dict(checks=["tasks"],follow_up="open_outbound",reassess=True),
                                 dict(checks=["timeline"],follow_up=next_action)])
    token=principal.set(dict(warehouse="W"))
    try:
        await build_diagnosis(Work,collect,verify).ainvoke(dict(text="设备影响入库和出库吗",analysis=True,
            fallback=False,signals=[]),context=N(planner=model,documents=None))
        assert read.await_count==count and model.await_count==2
        assert "False" in model.await_args.args[2]
    finally:
        principal.reset(token)
