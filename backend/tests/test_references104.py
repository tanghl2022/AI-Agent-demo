from wms_agent.apps.knowledge.references import documents
from wms_agent.apps.knowledge.semantic import select_hits
from wms_agent.apps.knowledge.answer import Status, finish
from wms_agent.apps.knowledge.diagnostics import RetrievalTrace, active_trace


def test_versions_and_cited_only():
    rows = [dict(base="仓库",title="复核",filename="复核.pdf",rev=rev,page=i,seq=i,
                 text=str(i),rrf=.1,section="流程") for i,rev in enumerate([1,2,1],1)]
    hits = select_hits(rows, [])
    docs = documents(hits,{1,2,3})
    assert len(docs)==2 and [c["index"] for c in docs[0]["citations"]] == [1,3]
    trace = RetrievalTrace(None)
    token = active_trace.set(trace)
    try:
        finish(Status.ANSWERED,"复核[2]",hits,{2})
        assert trace.attach({})["knowledgeAnswer"]["documents"] == [docs[1]]
    finally:
        active_trace.reset(token)
    assert documents(hits,set()) == []
    assert documents([dict(text="历史资料")],{1}) == []


async def test_access_contract(monkeypatch):
    from types import SimpleNamespace as N
    from unittest.mock import AsyncMock
    from fastapi import HTTPException
    import pytest
    from wms_agent.security import context
    from wms_agent.apps.warehouse.api.knowledge_router import knowledge
    monkeypatch.setattr(context, "allowed", lambda key: key=="inventory:read")
    call = AsyncMock(return_value=dict(filename="制度.md",pages=["原文"]))
    service = N(rag=N(call=call))
    data = dict(base="制度",title="仓库",rev=1,seq=2,mode="preview")
    request = N(json=AsyncMock(return_value=dict(action="reference",payload=data)))
    response = await knowledge(request,None,service,object())
    assert response.headers["cache-control"] == "no-store"
    call.assert_awaited_once_with("reference",data)
    for action,code in [("source",403),("reference",400)]:
        request.json.return_value = dict(action=action,payload={**data,"warehouse":"other"})
        with pytest.raises(HTTPException) as exc:
            await knowledge(request,None,service,object())
        assert exc.value.status_code == code
    assert call.await_count == 1


def test_original_bytes_and_legacy():
    from wms_agent.apps.knowledge.rag import ingest,rank
    import base64
    raw = base64.b64encode("缺货复核".encode()).decode()
    doc = ingest(dict(filename="复核.md",title="复核",base="仓储",content=raw))
    assert doc["original"] == raw
    doc.update(rev=1)
    doc["chunks"][0]["seq"] = 1
    assert rank([doc],"缺货")[0]["location"]["filename"] == "复核.md"
    doc.pop("filename")
    assert rank([doc],"缺货")[0]["location"]["filename"] == ""
