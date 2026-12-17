import base64
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from wms_agent.apps.knowledge.rag import KnowledgeCenter, ingest, rank
from wms_agent.apps.warehouse.agent.service import AgentService


def document(text):
    data = ingest(dict(base="测试", title="制度", filename="policy.md",
                       content=base64.b64encode(text.encode()).decode()))
    return dict(data, rev=2, chunks=[dict(c, seq=i) for i, c in enumerate(data["chunks"], 1)])


def test_local_chunk_overlap_and_alias():
    doc = document("冻结" + "甲"*480)
    assert len(doc["chunks"]) == 2
    assert doc["chunks"][1]["text"] == "甲"*62
    assert rank([doc], "锁库")[0]["source"].endswith("v2 p1 §1")
    with pytest.raises(ValueError):
        document("  ")


async def test_answer_only_sends_hits_and_validates_citations(monkeypatch):
    # This fixture supplies legacy corpus rows. Keep it independent of local model credentials.
    monkeypatch.delenv("WMS_PGVECTOR_ENABLED",raising=False)
    monkeypatch.delenv("WMS_SEMANTIC_CONFIG",raising=False)
    model = SimpleNamespace(ainvoke=AsyncMock(return_value=SimpleNamespace(content="双人复核[1]")))
    agent = AgentService(None)
    center = agent.rag = KnowledgeCenter(None, model)
    center.call = AsyncMock(side_effect=[[document("盘点双人复核"), document("其他机密")], {}, [], {},
                                         [document("盘点双人复核")], {}])
    reply = await agent.chat("test", "/rag 盘点")
    assert "双人复核[1]" in reply["answer"] and "v2 p1 §1" in reply["answer"]
    assert "其他机密" not in str(model.ainvoke.call_args)
    assert "未检索" in await center.answer("无关")
    model.ainvoke.assert_awaited_once()
    model.ainvoke.return_value.content = "错误[9]"
    assert "检索原文" in await center.answer("盘点")



@pytest.mark.parametrize("message,expected", [
    ("请问现金出库怎么申请？", "请问现金出库怎么申请？"),
    ("网点向金库领取现金的操作", "网点向金库领取现金的操作"),
    ("调拨申请审批流程", "调拨申请审批流程"),
    ("知识库问答：入库规则", "入库规则"),
    ("请帮我确认出库", None),
])
async def test_assistant_knowledge_before_document_guard(message, expected):
    from wms_agent.security.context import principal
    token = principal.set(dict(tenant="T",warehouse="W",sub="u",role="reader"))
    try:
        agent = AgentService(None)
        agent.rag = SimpleNamespace(answer=AsyncMock(return_value="资料[1]"))
        agent.documents = AsyncMock()
        from wms_agent.apps.warehouse.models.request_context import RequestContext
        ctx = RequestContext(conversation_id="test", user_id="u", tenant_id="T", warehouse_id="W", request_id="r")
        reply = await agent.chat("test", message, request_context=ctx)
        if expected:
            agent.rag.answer.assert_awaited_once_with(expected)
            assert reply["intent"] == "knowledge" and reply["answer"] == "资料[1]"
        else:
            agent.rag.answer.assert_not_awaited()
            assert "只读分析" in reply["answer"]
        agent.documents.assert_not_called()
    finally:
        principal.reset(token)
