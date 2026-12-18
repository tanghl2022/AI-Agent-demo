"""原始混合问句经真实意图、LangGraph 和检索编排回归。"""
from datetime import date
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.knowledge.rag import KnowledgeCenter
from wms_agent.apps.warehouse.agent.planning import Plan

QUESTION = "帮我查一下今天有哪些出库订单缺货，根据公司的仓库管理制度，这些订单应该如何处理？哪些需要主管审批？"


async def test_original(chat):
    ask, agent, _ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["knowledge"],analysis=True))
    data = agent.documents.return_value["data"]
    data.update(total=1, rows=[dict(doc="OUT-TEST",material="MAT001",lot="",state="SHORT",
                                    planned=10,actual=0,evidence="缺货")])
    model = N(ainvoke=AsyncMock(return_value=N(content='{"status":"PARTIAL","body":"先核对数量[1]"}')))
    agent.rag = KnowledgeCenter(None,model)
    agent.rag.search = AsyncMock(return_value=[dict(text="先核对数量，调拨需人工审批",source="管理制度"),
                                             dict(text="现金出库由主管审批",source="金库")])
    reply = await ask(QUESTION)
    day = str(date.today())
    agent.documents.assert_awaited_once_with("shipments",{"from":day,"to":day,"state":"SHORT"})
    assert "OUT-TEST" in reply["answer"] and "先核对数量" in reply["answer"]
    assert "主管审批" in reply["answer"] and reply["status"] == "PARTIAL"
    assert "现金出库" not in str(model.ainvoke.await_args)
    assert agent.rag.search.await_count == 2
    assert model.ainvoke.await_count == 1 and "OUT-TEST" not in str(model.ainvoke.await_args)


@pytest.mark.parametrize("question",["今天有哪些出库订单缺货，帮我审批这些订单","查今日入库订单并提交审批，参考管理制度"])
async def test_write(chat,question):
    ask,agent,_ = chat
    await ask(question)
    agent.documents.assert_not_awaited()
    agent.rag.answer.assert_not_awaited()


@pytest.mark.parametrize("denied",[True, False])
async def test_empty_or_denied(chat, denied):
    ask,agent,_ = chat
    if denied:
        agent.documents.return_value = dict(status=403)
    model = N(ainvoke=AsyncMock(return_value=N(content='{"status":"ANSWERED","body":"按制度复核[1]"}')))
    agent.rag = KnowledgeCenter(None,model)
    agent.rag.search = AsyncMock(return_value=[dict(text="复核",source="仓库规定")])
    reply = await ask("查今天未完成的入库订单，按管理制度怎么处理？")
    assert ("没有相应单据权限" if denied else "未查到符合条件") in reply["answer"]
    assert "按制度复核" in reply["answer"]
    assert agent.documents.await_args.args[1]["state"] == "UNFINISHED"
    assert ("FAILED" if denied else '"matched": false') in str(model.ainvoke.await_args)
    agent.rag.search.assert_awaited_once()


async def test_missing_policy_keeps_orders(chat):
    ask,agent,_ = chat
    agent.rag = KnowledgeCenter(None,None)
    agent.rag.search = AsyncMock(side_effect=PermissionError)
    reply = await ask(QUESTION)
    assert "已核对" in reply["answer"] and reply["status"] == "PARTIAL"
    agent.rag.search.assert_awaited_once()


async def test_explicit(chat):
    ask,agent,_ = chat
    await ask("/rag " + QUESTION)
    agent.documents.assert_not_awaited()
    agent.rag.answer.assert_awaited_once()


async def test_budget(chat):
    from wms_agent.observability.context import current
    from wms_agent.config import PLANNING
    from wms_agent.apps.warehouse.agent.planning.fusion import retrieve
    _,agent,_ = chat
    token = current.set(dict(calls=PLANNING.max_model_calls))
    try:
        assert (await retrieve(agent.rag,QUESTION))["status"] == "PARTIAL"
    finally:
        current.reset(token)


async def test_semantic_catalog(chat):
    from wms_agent.apps.warehouse.agent.capabilities.semantic import available
    from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
    _,agent,_ = chat
    for rag in (None,agent.rag):
        catalog = available(QUESTION,ReadAccess(agent.documents,rag),dict(warehouse="W"))
        assert ("knowledge" in catalog) == bool(rag)


async def test_material_with_policy(chat):
    ask,agent,_ = chat
    agent.investigation = N(stock=AsyncMock(return_value="库存记录"))
    agent.rag = KnowledgeCenter(None,None)
    agent.rag.search = AsyncMock(return_value=[])
    reply = await ask("查 MAT001 库存，按管理制度怎么处理？")
    assert "库存记录" in reply["answer"] and "未检索" in reply["answer"]
    agent.investigation.stock.assert_awaited_once_with("MAT001")


async def test_spoken_combination(chat):
    from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
    ask,agent,model = chat
    agent.rag = KnowledgeCenter(None,None)
    agent.rag.search = AsyncMock(return_value=[])
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ",confidence=1,
        targets=["今天发货缺货的有哪些","按公司规程该怎么处理"],capabilities=["shipments","knowledge"])
    reply = await ask("今天发货缺货的有哪些，按公司规程该怎么处理？")
    assert "已核对" in reply["answer"] and "未检索" in reply["answer"]
    assert agent.documents.await_args.args[1]["state"] == "SHORT"
    model.ainvoke.assert_awaited_once()
