from pathlib import Path
import json
from math import log2
from wms_agent.apps.knowledge.index import Index


def evaluate(strategy="rerank"):
    index = Index(Path(__file__).parent/"corpus/manifest.json")
    cases = {"锁库":"FREEZE","冻结明细":"DETAIL","采购建议":"SUPPLY","移仓":"MOVE",
             "盘库":"COUNT","库位":"MOVE","补货":"SUPPLY","薪资":None}
    rows = []
    for query, expected in cases.items():
        docs = index.search(("T001","WH001","reader"),query,strategy=strategy)
        topics = [d.citation.split()[0][1:] for d in docs]
        rank = topics.index(expected)+1 if expected in topics else None
        rows.append(dict(query=query, expected=expected, hits=topics,rank=rank,
                         passed=bool(rank) if expected else not topics))
    positive = [r for r in rows if r["expected"]]
    return dict(cases=rows, strategy=strategy,
                ndcg3=sum(1/log2(1+r["rank"]) if r["rank"] else 0 for r in positive)/len(positive),
                no_answer=sum(r["passed"] for r in rows if not r["expected"]),
                recall3=sum(r["passed"] for r in positive)/len(positive),
                mrr=sum(1/r["rank"] if r["rank"] else 0 for r in positive)/len(positive))


if __name__=="__main__":
    runs=[evaluate(s) for s in ("bm25","vector","hybrid","rerank")]
    result=runs[-1]
    print(json.dumps([{k:v for k,v in r.items() if k!="cases"} for r in runs],ensure_ascii=False))
    raise SystemExit(int(not all(r["passed"] for r in result["cases"])))
