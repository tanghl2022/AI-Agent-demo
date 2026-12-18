"""单物料缺货调查，使用真实复合图和隔离读取器。"""
from types import SimpleNamespace as N
from unittest.mock import AsyncMock

import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.investigation import Investigation
from wms_agent.apps.warehouse.agent.planning.contracts import Plan


@pytest.mark.parametrize("reserved,choice,reads", [
    (6, "holds", 2), (0, "holds", 1), (6, "stop", 1),
    (6, "stock", 1), (6, "write", 1), (None, "holds", 1),
])
async def test_follow_evidence(chat, reserved, choice, reads):
    ask, agent, _ = chat
    stock = AsyncMock(return_value=N(material_code="MAT001", total_qty=10,
                                   reserved_qty=reserved, frozen_qty=0, available_qty=4))
    agent.investigation = Investigation(None, N(query_stock=stock))
    agent.planner = AsyncMock(side_effect=[
        Plan(tasks=[key], analysis=key == "shipments")
        for key in ("shipments", "stock", choice)
    ])
    agent.documents.return_value["data"].update(total=1, rows=[dict(
        doc="OUT-PRIVATE", material="MAT001", lot="", state="SHORT",
        planned=2, actual=0, evidence="敏感明细")])
    result = await ask("今天 MAT001 的出库订单缺货，为什么？")
    stock.assert_awaited_once_with("MAT001")
    assert agent.documents.await_count == reads
    assert agent.planner.await_count == (3 if reserved else 2)
    assert "OUT-PRIVATE" not in str(agent.planner.await_args_list)
    assert "总库存" not in str(agent.planner.await_args_list)
    if reads == 2:
        assert "预占明细" in result["answer"]
        assert "不能确认" in result["answer"]

@pytest.mark.parametrize("state,follow", [("HELD", True), ("RELEASED", False), (None, False)])
async def test_reservation_first(chat, state, follow):
    ask, agent, _ = chat
    agent.investigation = N(stock=AsyncMock(return_value="物料库存"))
    agent.planner = AsyncMock(side_effect=[
        Plan(tasks=[key], analysis=key == "shipments")
        for key in ("shipments", "holds", "stock")
    ])

    def response(status):
        rows = [dict(doc="PRIVATE", material="MAT001", lot="", state=status,
                     planned=2, actual=0, evidence="敏感明细")] if status else []
        return dict(success=True, data=dict(warehouse="W", total=len(rows), rows=rows, summary="核查"))

    agent.documents.side_effect = [response("SHORT"), response(state)]
    await ask("今天 MAT001 的出库订单缺货，为什么？")
    assert agent.documents.await_count == 2
    assert agent.investigation.stock.await_count == int(follow)
    assert agent.planner.await_count == 2 + int(follow)
    assert "PRIVATE" not in str(agent.planner.await_args_list)
