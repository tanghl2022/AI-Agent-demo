import json
from unittest.mock import AsyncMock
import pytest
from wms_agent import semantic as sem


@pytest.fixture
def cfg(tmp_path,monkeypatch):
    path=tmp_path/"semantic.json"
    conf=dict(embedding=dict(model="bge-m3",url="http://localhost:1234/v1/embeddings"),
              reranker=dict(model="bge-reranker",url="http://localhost:1234/rerank"))
    path.write_text(json.dumps(conf))
    monkeypatch.setenv("WMS_SEMANTIC_CONFIG",str(path))
    return conf


def test_validate(cfg):
    assert sem.fingerprint(cfg["embedding"])!=sem.fingerprint(dict(cfg["embedding"],revision="2"))
    for bad in ([0]*1024,[1]*768,[float("nan")]*1024):
        with pytest.raises(ValueError):
            sem.validate([bad],1)


async def test_backfill(cfg,monkeypatch):
    rows=[dict(id=i,text=str(i),digest=str(i)) for i in (1,2)]
    call=AsyncMock(side_effect=[rows,dict(indexed=2)])
    monkeypatch.setattr(sem,"remote",AsyncMock(return_value={"data":[dict(index=i,embedding=[1+i]*1024) for i in (1,0)]}))
    assert (await sem.batch(call,"base"))["indexed"]==2
    name,args=call.await_args.args
    assert name=="vector-write" and args["items"][0]["vector"][0]==1
    assert args["items"][1]["id"]==2


async def test_rerank_and_degrade(cfg,monkeypatch):
    rows=[dict(base="b",title="doc",rev=1,page=1,seq=i,text=str(i),rrf=.02,context="父段") for i in range(4)]
    call=AsyncMock(return_value=rows)
    monkeypatch.setattr(sem,"remote",AsyncMock(side_effect=[
        {"data":[dict(index=0,embedding=[1]*1024)]},
        {"results":[dict(index=i,relevance_score=i) for i in range(4)]}]))
    hits=await sem.search(call,"入库","b")
    assert len(hits)==3 and hits[0]["text"]=="3" and hits[0]["context"]=="父段"
    assert len(call.await_args.args[1]["vector"])==1024
    monkeypatch.setattr(sem,"remote",AsyncMock(side_effect=TimeoutError()))
    hits=await sem.search(call,"入库","b")
    assert "vector" not in call.await_args.args[1] and "BM25" in hits[0]["warning"]
    assert hits[0]["text"]=="0"


async def test_no_model_no_hash_vectors(monkeypatch):
    monkeypatch.setattr(sem,"settings",lambda:dict(embedding={},reranker={}))
    call=AsyncMock(return_value=[])
    with pytest.raises(ValueError):
        await sem.batch(call,"base")
    call.assert_not_called()
    assert await sem.search(call,"入库","base")==[]
    call.assert_awaited_once_with("hybrid",dict(base="base",query="入库",encoder=""))
