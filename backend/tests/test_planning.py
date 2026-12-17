import asyncio
from datetime import date
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
from warehouse_chat import chat


async def test_compound_original(chat):
    ask, agent, model = chat
    agent.planner = AsyncMock(side_effect=TimeoutError)
    result = await ask("今天仓库整体运行情况怎么样？顺便帮我判断一下设备故障有没有影响出库效率。")
    assert result["status"] == "PARTIAL"
    assert "仓库运行概览" in result["answer"] and "无法判断" in result["answer"]
    assert agent.documents.await_count == 7
    agent.rag.answer.assert_not_called()
    model.ainvoke.assert_not_called()


async def test_compound_parallel_and_guard(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan, Review
    ask, agent, _ = chat
    seen = asyncio.Event()
    async def devices(tool, args):
        seen.set()
        assert tool == "vcs_device_overview"
        return dict(success=True,data=dict(simulation=True,warehouse="VCS-DEMO",devices=[
            dict(id="AGV02",type="AGV",state="OFFLINE",collectedAt="2026-01-01T00:00:00Z")]))
    async def docs(*args):
        await asyncio.wait_for(seen.wait(), 1)
        return dict(success=True,data=dict(warehouse="W",day=str(date.today()),rows=[],total=0))
    agent.devices = AsyncMock(side_effect=devices)
    agent.documents.side_effect = docs
    agent.planner = AsyncMock(side_effect=[
        Plan(tasks=["warehouse","devices","alarms","warehouse"], analysis=True),
        Review(checks=["timeline","tasks"])])
    reply = await ask("设备故障会不会影响出库效率？同时看看今天仓库运行概况")
    assert reply["status"] == "PARTIAL"
    assert all(x in reply["answer"] for x in ["仓库运行概览","AGV02","无法判断","演练","时间"])
    assert agent.planner.await_count == 2 and agent.devices.await_count == 1
    assert agent.documents.await_count == 7


async def test_compound_stock_no_model_invented_args(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.investigation = N(stock=AsyncMock(return_value="库存证据"))
    agent.planner = AsyncMock(return_value=Plan(tasks=["stock","device"],analysis=False))
    agent.devices = AsyncMock(return_value={"success":False})
    result = await ask("查询 MAT001 库存，顺便看看 ST01 的状态")
    agent.investigation.stock.assert_awaited_once_with("MAT001")
    agent.devices.assert_awaited_once_with("vcs_device_status",{"device_id":"ST01"})
    assert "库存证据" in result["answer"] and result["status"]=="PARTIAL"
    agent.planner.assert_awaited_once()


async def test_plan_conflict_and_denied_scope(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["stock"],analysis=True))
    agent.devices = AsyncMock(return_value={"success":False})
    for prefix in ("所有仓库","昨天","WH002","请重启"):
        reply = await ask(prefix+"，今天仓库情况和设备告警")
        assert reply["status"] == "CLARIFICATION_REQUIRED"
    agent.planner.assert_not_awaited()
    agent.devices.assert_not_awaited()
    agent.documents.assert_not_called()
    result = await ask("今天仓库运行如何？设备告警是否影响出库效率？")
    assert "仓库运行概览" in result["answer"] and "无法判断" in result["answer"]
    agent.planner.assert_awaited_once()
    agent.devices.assert_awaited_once_with("vcs_active_alarms",{})


async def test_two_documents_filters_and_no_punctuation(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["receipts","shipments"],analysis=False))
    reply = await ask("看看今天未完成的入库订单和出库订单")
    assert reply["status"]=="SUCCESS"
    assert {c.args[0] for c in agent.documents.await_args_list}=={"receipts","shipments"}
    assert all(c.args[1]["state"]=="UNFINISHED" for c in agent.documents.await_args_list)


async def test_compound_no_duplicate_daily_reads(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["warehouse","shipments"],analysis=False))
    reply = await ask("今天仓库运行情况怎么样？顺便列出今天的出库订单")
    assert "仓库运行概览" in reply["answer"] and "出库订单" in reply["answer"]
    assert agent.documents.await_count == 7


async def test_token_budget_skip_review(chat):
    from wms_agent.observability.context import current
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["warehouse"],analysis=True))
    token=current.set(dict(input=12000,output=2,missing=0,tools=[],calls=1))
    try:
        reply = await ask("今天仓库运行情况怎么样？设备故障影响出库吗？")
        assert "仓库运行概览" in reply["answer"]
        agent.planner.assert_not_awaited()
    finally:
        current.reset(token)


async def test_multi_material_isolation(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.investigation = N(stock=AsyncMock(side_effect=lambda code:"库存 "+code))
    agent.planner = AsyncMock(return_value=Plan(tasks=["stock"],analysis=False))
    reply = await ask("查询 MAT001 库存，顺便查 MAT002 库存")
    assert reply["status"]=="SUCCESS"
    assert "库存 MAT001" in reply["answer"] and "库存 MAT002" in reply["answer"]
    assert agent.investigation.stock.await_count == 2


async def test_compound_scoped_codes_never_expand_document_search(chat):
    ask, agent, _ = chat
    agent.planner = AsyncMock()
    reply = await ask("今天仓库整体运行怎么样？顺便查出库订单 OUT-123 的设备故障")
    assert reply["status"]=="CLARIFICATION_REQUIRED"
    agent.documents.assert_not_called()
    agent.planner.assert_not_awaited()


async def test_compound_different_order_filters(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["shipments","receipts"],analysis=False))
    await ask("今天未完成的入库订单和已完成的出库订单")
    assert {c.args[0]:c.args[1]["state"] for c in agent.documents.await_args_list} == {
        "shipments":"DONE","receipts":"UNFINISHED"}


async def test_device_unavailable_stock_only_preserves_answer(chat):
    from wms_agent.apps.warehouse.agent.planning import Plan
    ask, agent, _ = chat
    agent.investigation = N(stock=AsyncMock(return_value="库存查询成功"))
    agent.planner = AsyncMock(return_value=Plan(tasks=["stock"],analysis=False))
    result = await ask("看看 MAT001 库存，顺便查 ST01 的状态")
    assert result["status"]=="PARTIAL" and "库存查询成功" in result["answer"]
    assert "未启用" in result["answer"]


async def test_v61_trace_and_restricted_review(chat):
    from wms_agent.apps.warehouse.agent.events.event_context import set_event_publisher, reset_event_publisher
    from wms_agent.apps.warehouse.agent.planning import Plan, Review
    ask, agent, _ = chat
    publisher = N(publish=AsyncMock())
    marker = set_event_publisher(publisher)
    try:
        agent.planner = AsyncMock(side_effect=[Plan(tasks=["warehouse","alarms"],analysis=True),
                                               Review(checks=["counts","tasks"])])
        agent.devices = AsyncMock(return_value={"success":False})
        reply = await ask("今天仓库运行情况怎么样？设备故障影响出库效率吗？")
        assert "盘点差异单" not in reply["answer"]
        assert "无法判断" in reply["answer"] and reply["status"] == "PARTIAL"
        events = [c.kwargs["data"] for c in publisher.publish.await_args_list if c.kwargs["node"]=="investigation"]
        assert any(e.get("toolName")=="演练活动告警" and e.get("success") is False for e in events)
        assert any(e.get("toolName")=="今日仓库概览" and e.get("success") is True for e in events)
        assert "TEST" not in str(agent.planner.await_args) and "warehouse" in str(agent.planner.await_args)
    finally:
        reset_event_publisher(marker)
