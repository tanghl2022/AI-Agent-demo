import json
from unittest.mock import AsyncMock
import pytest
from wms_agent.apps.knowledge import semantic as sem


@pytest.fixture
def cfg(tmp_path,monkeypatch):
    monkeypatch.delenv("WMS_PGVECTOR_ENABLED",raising=False)
    path=tmp_path/"semantic.json"
    conf=dict(embedding=dict(model="bge-m3",url="http://localhost:1234/v1/embeddings"),
              reranker=dict(model="bge-reranker",url="http://localhost:1234/rerank"))
    path.write_text(json.dumps(conf))
    monkeypatch.setenv("WMS_SEMANTIC_CONFIG",str(path))
    return conf


def test_dotenv_ollama_priority_and_fingerprint(monkeypatch):
    monkeypatch.setenv("WMS_EMBEDDING_PROVIDER","local")
    monkeypatch.setenv("WMS_SEMANTIC_CONFIG","missing.json")
    monkeypatch.setenv("WMS_PGVECTOR_ENABLED","true")
    monkeypatch.setenv("WMS_EMBEDDING_URL","http://127.0.0.1:11434/v1/embeddings")
    monkeypatch.setenv("WMS_EMBEDDING_MODEL","qwen3-embedding:4b")
    monkeypatch.setenv("WMS_EMBEDDING_REVISION","abc")
    monkeypatch.setenv("WMS_EMBEDDING_DIMENSIONS","1024")
    monkeypatch.setenv("WMS_EMBEDDING_BATCH_SIZE","2")
    entry=sem.settings()["embedding"]
    assert sem.active() and entry["batchSize"]==2
    assert sem.fingerprint(entry)==sem.fingerprint(dict(model="qwen3-embedding:4b",
        url="http://127.0.0.1:11434/v1/embeddings",revision="abc",dimensions=1024))
    monkeypatch.setenv("WMS_EMBEDDING_DIMENSIONS","2560")
    with pytest.raises(ValueError):
        sem.settings()


def test_online_is_opt_in_and_isolated(monkeypatch):
    monkeypatch.setenv("WMS_PGVECTOR_ENABLED","true")
    monkeypatch.setenv("WMS_EMBEDDING_PROVIDER","local")
    monkeypatch.setenv("WMS_EMBEDDING_URL","http://127.0.0.1:11434/v1/embeddings")
    monkeypatch.setenv("WMS_ONLINE_EMBEDDING_URL","https://example.invalid/v1")
    monkeypatch.setenv("WMS_ONLINE_EMBEDDING_MODEL","remote")
    monkeypatch.setenv("WMS_ONLINE_EMBEDDING_DIMENSIONS","")
    monkeypatch.setenv("WMS_ONLINE_RERANK_URL","")
    local=sem.settings()["embedding"]
    monkeypatch.setenv("WMS_EMBEDDING_PROVIDER","online")
    monkeypatch.setenv("WMS_ONLINE_EMBEDDING_API_KEY","")
    with pytest.raises(ValueError):
        sem.settings()
    monkeypatch.setenv("WMS_ONLINE_EMBEDDING_API_KEY","placeholder")
    cfg=sem.settings()
    entry=cfg["embedding"]
    assert entry["url"]=="https://example.invalid/v1/embeddings"
    assert entry["keyEnv"]=="WMS_ONLINE_EMBEDDING_API_KEY" and entry["model"]=="remote"
    assert "dimensions" not in entry and not sem.enabled(cfg["reranker"])
    assert sem.fingerprint(local)!=sem.fingerprint(entry)
    monkeypatch.setenv("WMS_EMBEDDING_PROVIDER","local")
    assert sem.settings()["embedding"]==local
    monkeypatch.setenv("WMS_EMBEDDING_PROVIDER","typo")
    with pytest.raises(ValueError):
        sem.settings()


def test_validate(cfg):
    assert sem.fingerprint(cfg["embedding"])!=sem.fingerprint(dict(cfg["embedding"],revision="2"))
    for bad in ([0]*1024,[1]*768,[float("nan")]*1024):
        with pytest.raises(ValueError):
            sem.validate([bad],1)


async def test_ollama_dimensions(cfg,monkeypatch):
    entry=dict(cfg["embedding"],model="qwen3-embedding:4b",dimensions=1024)
    remote=AsyncMock(return_value={"data":[dict(index=0,embedding=[1]*1024)]})
    monkeypatch.setattr(sem,"remote",remote)
    await sem.embed(entry,["盘点"])
    remote.assert_awaited_once_with(entry,{"input":["盘点"],"dimensions":1024})
    assert sem.fingerprint(entry)!=sem.fingerprint(dict(entry,dimensions=2560))
    remote.return_value={"data":[dict(index=0,embedding=[1]*2560)]}
    with pytest.raises(ValueError):
        await sem.embed(entry,["盘点"])


async def test_backfill(cfg,monkeypatch):
    rows=[dict(id=i,text=str(i),digest=str(i)) for i in (1,2)]
    call=AsyncMock(side_effect=[rows,dict(indexed=2)])
    monkeypatch.setattr(sem,"remote",AsyncMock(return_value={"data":[dict(index=i,embedding=[1+i]*1024) for i in (1,0)]}))
    assert (await sem.batch(call,"base"))["indexed"]==2
    name,args=call.await_args.args
    assert name=="vector-write" and args["items"][0]["vector"][0]==1
    assert args["items"][1]["id"]==2


async def test_small_cpu_batch_continues(cfg,monkeypatch):
    cfg["embedding"]["batchSize"]=2
    monkeypatch.setattr(sem,"settings",lambda:cfg)
    rows=[dict(id=i,text=str(i),digest=str(i)) for i in range(3)]
    call=AsyncMock(side_effect=[rows,dict(indexed=2)])
    embed=AsyncMock(return_value=[[1]*1024,[2]*1024])
    monkeypatch.setattr(sem,"embed",embed)
    assert await sem.batch(call,"base")==dict(indexed=2,more=True)
    embed.assert_awaited_once_with(cfg["embedding"],["0","1"])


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


async def test_online_rejects_unpublished(cfg,monkeypatch):
    monkeypatch.setattr(sem,"settings",lambda:dict(cfg,provider="online"))
    embed=AsyncMock()
    monkeypatch.setattr(sem,"embed",embed)
    for row in [{},{"published":False}]:
        call=AsyncMock(return_value=[{"published":True},row])
        with pytest.raises(ValueError):
            await sem.batch(call,"base")
        assert call.await_args.args[1]["publishedOnly"] is True
    embed.assert_not_called()
