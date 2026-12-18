import pytest
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.investigation import Investigation
from wms_agent.apps.warehouse.agent.planning.contracts import Plan


@pytest.mark.parametrize("reserved,restriction,reads", [(3,"",2),(0,"",1),(3,"，不要查预占明细",1)])
async def test_without_shortage(chat, reserved, restriction, reads):
    ask, agent, _ = chat
    stock = AsyncMock(return_value=N(material_code="MAT001", total_qty=8,
                                   reserved_qty=reserved, frozen_qty=0, available_qty=5))
    agent.investigation = Investigation(None,N(query_stock=stock))
    agent.planner = AsyncMock(side_effect=[Plan(tasks=["stock","shipments"],analysis=True),
                                          Plan(tasks=["holds"],analysis=False)])
    result = await ask("今天 MAT001 的出库订单，库存为什么偏低？"+restriction)
    assert agent.documents.await_count == reads
    assert "订单记录显示缺货" not in result["answer"]
    assert "总库存" not in str(agent.planner.await_args_list)
