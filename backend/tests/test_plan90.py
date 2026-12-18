from datetime import date
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.apps.warehouse.agent.planning.contracts import ExecutionPlan
from wms_agent.security.context import principal

QUESTION = "今天仓库整体运行情况怎么样？帮我查一下 MAT001 目前还有多少库存、多少可用、存放在哪些库位，同时看看今天有哪些出库订单还没有完成。"


async def test_four_goals(chat):
    ask, agent, model = chat
    principal.get()["permissions"] = ["transfer:request"]
    async def batch(checks):
        assert len(checks)==8
        return [dict(success=True,data=dict(warehouse="W",day=str(date.today()),rows=[],total=0)) for _ in checks]
    agent.documents.overview_batch = AsyncMock(side_effect=batch)
    agent.investigation = N(stock=AsyncMock(return_value="库存"),locations=AsyncMock(return_value="库位"))
    agent.planner = AsyncMock(return_value=dict(tasks=["warehouse","stock","locations","shipments"],analysis=False))
    result = await ask(QUESTION)
    assert result["status"]=="SUCCESS"
    agent.documents.overview_batch.assert_awaited_once()
    agent.documents.assert_awaited_once()
    kind, filters = agent.documents.await_args.args
    assert kind=="shipments" and filters["state"]=="UNFINISHED" and "material" not in filters
    assert filters["from"]==filters["to"]==str(date.today())
    agent.investigation.stock.assert_awaited_once_with("MAT001")
    agent.investigation.locations.assert_awaited_once_with("MAT001")
    agent.planner.assert_awaited_once()
    model.ainvoke.assert_not_awaited()


@pytest.mark.parametrize("bad", [True,False])
async def test_single_call_plan(chat,bad):
    ask, agent, model = chat
    agent.planner = AsyncMock()
    keys = ["shipments","receipts"]
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=.96,
        targets=["没发走","没收进来"], capabilities=["write","receipts"] if bad else keys,unfinished=keys)
    result = await ask("今天哪些货没发走，哪些还没收进来？")
    assert result["status"] == ("CLARIFICATION_REQUIRED" if bad else "SUCCESS")
    assert agent.documents.await_count == (0 if bad else 2)
    agent.planner.assert_not_awaited()
    model.ainvoke.assert_awaited_once()


def test_unregistered_plan():
    with pytest.raises(ValueError):
        ExecutionPlan(tasks=["unknown"],analysis=False,fallback=False,notices=[]).validated()


async def test_reuse_today_shipments_and_preserve_material_scope(chat):
    ask, agent, _ = chat
    async def batch(checks):
        return [dict(success=True,data=dict(warehouse="W",day=str(date.today()),rows=[],total=0,summary=""))
                for _ in checks]
    agent.documents.overview_batch = AsyncMock(side_effect=batch)
    agent.planner = AsyncMock(return_value=dict(tasks=["warehouse","shipments"],analysis=False))
    reply = await ask("今天仓库运行情况，同时查今日出库订单")
    assert reply["status"]=="SUCCESS"
    agent.documents.assert_not_awaited()
    agent.documents.overview_batch.assert_awaited_once()
    await ask("今天仓库运行情况，同时查 MAT001 还没有完成的出库订单")
    agent.documents.assert_awaited_once()
    assert agent.documents.await_args.args[1]["material"]=="MAT001"
    assert agent.documents.await_args.args[1]["state"]=="UNFINISHED"


async def test_wrong_order_state_rejected(chat):
    ask, agent, _ = chat
    agent.documents.return_value = dict(success=True,data=dict(warehouse="W",day=str(date.today()),
        rows=[dict(doc="OUT",material="M",state="DONE",lot="",planned=1,actual=1,evidence="hidden")],
        total=1,summary=""))
    agent.planner = AsyncMock(return_value=dict(tasks=["shipments","receipts"],analysis=False))
    result = await ask("今天未完成的入库订单和未完成的出库订单")
    assert result["status"]=="FAILED" and "hidden" not in result["answer"]
