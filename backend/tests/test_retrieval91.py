"""隔离检索结果，验证诊断不改变授权和生成路径。"""
import asyncio
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from wms_agent.apps.knowledge import semantic
from wms_agent.apps.knowledge.rag import KnowledgeCenter
from wms_agent.apps.knowledge.diagnostics import RetrievalTrace, active_trace


@pytest.mark.parametrize("mode", ["normal","empty","fallback","badref","rerank","denied"])
async def test_trace(monkeypatch,mode):
    monkeypatch.setattr(semantic, "active", lambda: True)
    monkeypatch.setattr(semantic, "settings", lambda: dict(embedding=dict(url="private",model="test"),
        reranker=dict(url="private") if mode=="rerank" else {}))
    monkeypatch.setattr(semantic, "embed", AsyncMock(return_value=[[1.]],side_effect=ValueError if mode=="fallback" else None))
    monkeypatch.setattr(semantic, "rerank", AsyncMock(side_effect=ValueError))
    model = N(ainvoke=AsyncMock(return_value=N(content="答[9]" if mode=="badref" else "答[1]")))
    center = KnowledgeCenter(None, model)
    rows = [dict(base="操作",title="规则",rev=2,page=3,seq=i,text="标题",context="正文 password=private",
                 rrf=.03,bm25=1.5,distance=None) for i in range(5)]
    center.call = AsyncMock(side_effect=PermissionError("private") if mode=="denied" else
                            [[] if mode=="empty" else rows, {}])
    emit = AsyncMock()
    trace = RetrievalTrace(emit)
    token = active_trace.set(trace)
    try:
        if mode=="denied":
            with pytest.raises(PermissionError):
                await center.answer("问题")
        else:
            await center.answer("问题")
    finally:
        active_trace.reset(token)
    report = trace.attach({})["execution"]["knowledge"]
    assert "private" not in str(report) and "正文" not in str(emit.await_args_list)
    assert emit.await_count == len(trace.steps)*2
    if mode in {"empty","denied"}:
        model.ainvoke.assert_not_awaited()
        assert not trace.sources
    else:
        assert len(trace.sources)==3 and "返回 5 个候选" in str(report)
        assert trace.sources[0]["cited"] == (mode!="badref")
        assert "正文" in trace.sources[0]["preview"]
        assert trace.sources[0]["scores"]=={"RRF":.03,"BM25":1.5}
        if mode=="fallback":
            assert "向量服务不可用" in str(report)
        if mode=="rerank":
            assert "保留融合顺序" in str(report)


async def test_concurrent_requests(monkeypatch):
    monkeypatch.setattr(semantic,"active",lambda:False)
    from wms_agent.apps.knowledge import rag
    monkeypatch.setattr(rag,"rank",lambda rows,q:[dict(source=q,text=q,similarity=.6)])
    async def ask(q):
        trace=RetrievalTrace(AsyncMock())
        mark=active_trace.set(trace)
        try:
            center=KnowledgeCenter(None,N(ainvoke=AsyncMock(return_value=N(content="[1]"))))
            center.call=AsyncMock(side_effect=[[],{}])
            await center.answer(q)
            return trace.sources[0]["source"]
        finally:
            active_trace.reset(mark)
    assert await asyncio.gather(ask("A"),ask("B"))==["A","B"]
    assert active_trace.get() is None


async def test_stream_includes_stages_and_authorized_evidence(monkeypatch):
    import json
    from wms_agent.apps.warehouse.api.agent_stream_router import chat_stream, AgentStreamRequest
    from wms_agent.apps.warehouse.agent.service import AgentService
    monkeypatch.setattr(semantic, "active", lambda: True)
    monkeypatch.setattr(semantic, "settings", lambda: dict(embedding={},reranker={}))
    service = AgentService(None)
    service.rag = KnowledgeCenter(None,N(ainvoke=AsyncMock(return_value=N(content="核对[1]"))))
    service.rag.call = AsyncMock(side_effect=[[dict(base="授权库",title="规程",rev=1,page=2,seq=3,
        text="标题",context="标题和正文 password=secret",rrf=.02)],{}])
    response = await chat_stream(AgentStreamRequest(conversationId="c",message="/rag 库管员操作规则"),service,None)
    chunks = [part async for part in response.body_iterator]
    assert "secret" not in str(chunks)
    assert "知识检索" in str(chunks[:-1]) and "标题和正文" not in str(chunks[:-1])
    data = json.loads(chunks[-1].split("data: ")[1])["data"]
    assert data["card"]["type"]=="execution"
    source = data["execution"]["knowledge"]["sources"][0]
    assert source["chunk"]=="标题" and source["expanded"] and source["cited"]
    assert "标题和正文" in source["preview"]
