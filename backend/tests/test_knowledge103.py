"""通用知识能力绑定与模型选用契约。"""
from unittest.mock import AsyncMock
from warehouse_chat import chat
from wms_agent.apps.knowledge.rag import KnowledgeCenter
from wms_agent.apps.warehouse.agent.capabilities.catalog import bind_tools
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.apps.warehouse.agent.planning import Plan

QUESTION = "今天缺货的出库订单有哪些？这种情况公司一般要求我们怎么办？"


async def test_choose_without_policy_keyword(chat):
    ask,agent,_ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["shipments","knowledge"],analysis=True))
    agent.rag = KnowledgeCenter(None,None)
    agent.rag.search = AsyncMock(return_value=[])
    reply = await ask(QUESTION)
    agent.rag.search.assert_awaited_once_with(QUESTION, kind="answer")
    assert "岗位职责" in agent.planner.await_args.args[1]
    assert agent.documents.await_args.args[1]["state"] == "SHORT"
    assert "企业知识检索" in reply["answer"]


async def test_decline_despite_keyword(chat):
    ask,agent,_ = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["shipments"],analysis=False))
    agent.rag.search = AsyncMock()
    reply = await ask("只查今日出库订单，不用查制度")
    agent.planner.assert_awaited_once()
    agent.rag.search.assert_not_awaited()
    assert "企业知识检索" not in reply["answer"]


async def test_binding_scope(chat):
    _,agent,_ = chat
    access = ReadAccess(None,agent.rag,bindings={"knowledge":("unknown",None)})
    assert not bind_tools(QUESTION,access,None)
    assert not bind_tools(QUESTION,ReadAccess(None,None),{"warehouse":"W"})
    assert bind_tools(QUESTION,access,{"warehouse":"W"})["knowledge"].label == "企业知识检索"
    agent.rag.answer.assert_not_awaited()
