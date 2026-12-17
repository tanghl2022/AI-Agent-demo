from unittest.mock import AsyncMock
from evaluations.retrieval import evaluate
from wms_agent.apps.knowledge import semantic


async def test_parent_diversity(monkeypatch):
    monkeypatch.setattr(semantic,"settings",lambda:dict(embedding={},reranker={}))
    rows=[dict(base="b",title="t",rev=1,page=1,seq=i,text=str(i),context=c,rrf=1)
          for i,c in enumerate(["A","A","B","C"])]
    hits=await semantic.search(AsyncMock(return_value=rows),"出库","b")
    assert [h["context"] for h in hits]==["A","B","C"]


def test_rankings():
    for s in ("bm25","vector","hybrid","rerank"):
        r=evaluate(s)
        assert 0<=r["mrr"]<=r["ndcg3"]<=1 and r["no_answer"]==1
