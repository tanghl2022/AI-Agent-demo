"""从聊天入口核对目标、实际调用和证据。"""
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.apps.warehouse.agent.planning import workflow
from wms_agent.observability.context import current, execution_summary


@pytest.mark.parametrize("text", [
    "MAT001 我手头还有几件，去哪儿取？", "MAT001 还有多少货，放在哪儿？",
    "MAT001 在什么地方，可以用的有多少？", "我想拿 MAT001，现在还有多少，去哪个库位拿？",
    "MAT001 的数量和位置给我一下", "MAT001 剩几箱，从哪里拿？"])
async def test_both_goals(chat, text):
    ask, agent, model = chat
    views = agent.investigation = N(stock=AsyncMock(return_value="总量120，可用81"),
                                    locations=AsyncMock(return_value="A-001 数量101"))
    reply = await ask(text)
    assert reply["status"] == "SUCCESS" and "可用81" in reply["answer"] and "数量101" in reply["answer"]
    views.stock.assert_awaited_once_with("MAT001")
    views.locations.assert_awaited_once_with("MAT001")
    model.ainvoke.assert_not_awaited()


async def test_missing_demand(chat):
    ask, agent, _ = chat
    result = await ask("帮我看看 MAT001 够不够用，顺便看看存放位置。")
    assert result["status"] == "CLARIFICATION_REQUIRED" and "多少" in result["answer"]
    agent.documents.assert_not_awaited()


@pytest.mark.parametrize("failure", [True, False])
async def test_only_missing_goal_replanned(failure):
    views = N(stock=AsyncMock(return_value="库存", side_effect=TimeoutError if failure else None),
              locations=AsyncMock(return_value="A-001 数量101"))
    access = ReadAccess(None,None,investigation=views,planner=AsyncMock(return_value=dict(tasks=["locations"],analysis=False)))
    mark = current.set(dict(input=0,output=0,calls=0,missing=0,tools=[]))
    try:
        result = await workflow.ainvoke(dict(text="MAT001 手头有几件，去哪儿取？", material_pair=True),context=access)
        rows = execution_summary()["execution"]["goals"]
        assert result["status"] == ("PARTIAL" if failure else "SUCCESS")
        assert sum(row["covered"] for row in rows) == (1 if failure else 2)
        assert [row["capability"] for row in rows if row["supplemental"]] == ["stock"]
        views.stock.assert_awaited_once()
        views.locations.assert_awaited_once()
    finally:
        current.reset(mark)


async def test_single_intent_does_not_discard_explicit_targets(chat):
    from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="QUERY_LOCATION", confidence=.94,
        material_code="MAT001", targets=["余量如何","存于何处"])
    agent.investigation = N(run=AsyncMock(return_value=None),stock=AsyncMock(return_value="剩余 20"),
                            locations=AsyncMock(return_value="A-001"))
    agent.planner = AsyncMock(return_value=dict(tasks=["stock","locations"], analysis=False))
    result = await ask("MAT001 余量如何，存于何处？")
    assert result["status"]=="SUCCESS" and "剩余 20" in result["answer"] and "A-001" in result["answer"]


@pytest.mark.parametrize("scope", ["昨天", "跨仓", "提交审批"])
async def test_scope_precedes_coverage(chat, scope):
    ask, agent, _ = chat
    agent.investigation = N(stock=AsyncMock(),locations=AsyncMock())
    await ask(scope + " MAT001 还有几件，去哪儿取？")
    agent.investigation.stock.assert_not_awaited()
    agent.investigation.locations.assert_not_awaited()
