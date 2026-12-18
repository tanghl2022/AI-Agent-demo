"""Server-only model configuration and pgvector retrieval over the scoped knowledge tool."""
import asyncio
from .diagnostics import step
import hashlib
import json
import logging
import math
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from wms_agent.apps.knowledge.index import ALIASES
from wms_agent.observability.context import measured

log=logging.getLogger(__name__)
_jobs=set()
_limit=asyncio.Semaphore(1)


def active():
    return os.getenv("WMS_PGVECTOR_ENABLED","").lower()=="true" or bool(os.getenv("WMS_SEMANTIC_CONFIG"))


def environment():
    provider=os.getenv("WMS_EMBEDDING_PROVIDER","local").strip().lower()
    if provider not in ("local","online"):
        raise ValueError
    online=provider=="online"
    root="WMS_ONLINE_" if online else "WMS_"
    data={"provider":provider}
    for key,part,default in (("embedding","EMBEDDING_","qwen3-embedding:4b"),
                             ("reranker","RERANK_","BAAI/bge-reranker-v2-m3")):
        prefix=root+part
        url=os.getenv(prefix+"URL","").strip()
        if key=="embedding" and url.rstrip("/").endswith("/v1"):
            url=url.rstrip("/")+"/embeddings"
        name=os.getenv(prefix+"MODEL","" if online else default).strip()
        if online:
            if key=="embedding" or url:
                if not name or urlsplit(url).scheme!="https" or not os.getenv(prefix+"API_KEY","").strip():
                    raise ValueError
        elif url and urlsplit(url).hostname not in ("127.0.0.1","localhost","::1"):
            raise ValueError
        data[key]=dict(model=name or default,url=url,
                       localPath="" if online else os.getenv(prefix+"LOCAL_PATH","").strip(),
                       keyEnv=prefix+"API_KEY",revision=os.getenv(prefix+"REVISION","1"))
    entry=data["embedding"]
    prefix=root+"EMBEDDING_"
    entry["batchSize"]=int(os.getenv(prefix+"BATCH_SIZE","8"))
    entry["timeoutSeconds"]=int(os.getenv(prefix+"TIMEOUT","60"))
    if not 1<=entry["batchSize"]<=8 or not 1<=entry["timeoutSeconds"]<=600:
        raise ValueError
    if os.getenv(prefix+"DIMENSIONS"):
        entry["dimensions"]=int(os.environ[prefix+"DIMENSIONS"])
    return data


def settings():
    try:
        data=(environment() if os.getenv("WMS_PGVECTOR_ENABLED","").lower()=="true" else
              json.loads(Path(os.environ["WMS_SEMANTIC_CONFIG"]).read_text(encoding="utf-8-sig")))
        for key in ("embedding","reranker"):
            entry=data[key]
            if key=="embedding" and "dimensions" in entry and entry["dimensions"]!=1024:
                raise ValueError
            if not isinstance(entry.get("model"),str) or not 0<len(entry["model"])<=128:
                raise ValueError
            url=entry.get("url","")
            if url:
                parts=urlsplit(url)
                if entry.get("localPath") or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
                    raise ValueError
                if parts.scheme!="https" and not (parts.scheme=="http" and parts.hostname in ("localhost","127.0.0.1","::1")):
                    raise ValueError
        return data
    except Exception:
        raise ValueError("请检查 backend/.env 中的向量及精排服务配置") from None


def enabled(entry):
    return bool(entry.get("url") or entry.get("localPath"))


def fingerprint(entry):
    if not enabled(entry):
        return ""
    value=[entry.get(k,"") for k in ("model","url","localPath","revision")]
    if "dimensions" in entry:
        value.append(entry["dimensions"])
    return hashlib.sha256(json.dumps(value,ensure_ascii=False).encode()).hexdigest()


@lru_cache(maxsize=2)
def model(path,rerank,revision):
    from sentence_transformers import SentenceTransformer,CrossEncoder
    cls=CrossEncoder if rerank else SentenceTransformer
    return cls(str(Path(path).resolve(strict=True)),device="cpu",local_files_only=True,trust_remote_code=False)


async def remote(entry,payload):
    key=os.getenv(entry.get("keyEnv",""),"")
    headers={"Authorization":"Bearer "+key} if key else {}
    async with httpx.AsyncClient(timeout=entry.get("timeoutSeconds",60),trust_env=False) as client:
        from wms_agent.observability.context import now
        from wms_agent.observability.usage import record_usage
        start = now()
        data = None
        try:
            r=await client.post(entry["url"],headers=headers,json={"model":entry["model"],**payload})
            r.raise_for_status()
            data = r.json()
            return data
        finally:
            usage = data.get("usage") if isinstance(data, dict) else None
            embedding = "input" in payload
            counts = None
            if isinstance(usage, dict) and embedding:
                counts = dict(input_tokens=usage.get("prompt_tokens", usage.get("total_tokens")), output_tokens=0)
            record_usage(counts, entry.get("model"), start, data is not None, "embedding" if embedding else "rerank")


def validate(vectors,n):
    if not isinstance(vectors,list) or len(vectors)!=n:
        raise ValueError("向量返回条数不符")
    for v in vectors:
        if not isinstance(v,list) or len(v)!=1024 or any(type(x) not in (float,int) or not math.isfinite(x) for x in v):
            raise ValueError("需要 1024 维有限数值向量")
        norm=math.hypot(*v)
        if not 0<norm<math.inf:
            raise ValueError("不支持零向量或异常向量")
    return vectors


async def embed(entry,texts):
    if not enabled(entry):
        raise ValueError("请先配置 BGE-M3 模型地址或本地目录")
    try:
        if entry.get("url"):
            payload={"input":texts}
            if "dimensions" in entry:
                payload["dimensions"]=entry["dimensions"]
            data=(await remote(entry,payload))["data"]
            rows=sorted(data,key=lambda r:r["index"])
            if [r["index"] for r in rows]!=list(range(len(texts))):
                raise ValueError
            vectors=[r["embedding"] for r in rows]
        else:
            def encode():
                engine=model(entry["localPath"],False,entry.get("revision","1"))
                return engine.encode(texts,normalize_embeddings=True).tolist()
            async with _limit:
                vectors=await asyncio.to_thread(encode)
    except Exception:
        raise ValueError("Embedding 调用失败，请检查服务、密钥或本地模型依赖") from None
    return validate(vectors,len(texts))


async def rerank(entry,query,rows):
    texts=[r["text"] for r in rows]
    if entry.get("url"):
        items=(await remote(entry,{"query":query,"documents":texts,"top_n":len(rows)}))["results"]
        if sorted(i["index"] for i in items)!=list(range(len(rows))):
            raise ValueError
        scores=[i["relevance_score"] for i in sorted(items,key=lambda x:x["index"])]
    else:
        def predict():
            engine=model(entry["localPath"],True,entry.get("revision","1"))
            return engine.predict([(query,t) for t in texts]).reshape(-1).tolist()
        async with _limit:
            scores=await asyncio.to_thread(predict)
    if len(scores)!=len(rows) or not all(math.isfinite(s) for s in scores):
        raise ValueError
    return sorted([dict(r,rerank=s) for r,s in zip(rows,scores)],key=lambda r:-r["rerank"])


async def status(call,base):
    cfg=settings()
    e=cfg["embedding"]
    stats=await call("vector-status",dict(base=base,encoder=fingerprint(e)))
    return dict(stats,provider=cfg.get("provider","legacy"),embedding=e["model"] if enabled(e) else "",
                reranker=cfg["reranker"]["model"] if enabled(cfg["reranker"]) else "")


async def batch(call,base,scope=None):
    cfg=settings()
    entry=cfg["embedding"]
    online=cfg.get("provider")=="online"
    if not enabled(entry):
        raise ValueError("请先配置 Embedding 模型")
    args=dict(base=base,encoder=fingerprint(entry))
    if online:
        args["publishedOnly"]=True
    rows=await call("vector-pending",{**(scope or {}),**args})
    if online and any(row.get("published") is not True for row in rows):
        raise ValueError("线上仅允许已发布且启用的切片")
    if not rows:
        return {"indexed":0,"more":False}
    size=entry.get("batchSize",8)
    if type(size) is not int or not 1<=size<=8:
        raise ValueError("向量批次大小必须在 1 到 8 之间")
    rows=rows[:size]
    values=await measured("embedding_batch",embed(entry,[r["text"] for r in rows]))
    items=[dict(id=r["id"],digest=r["digest"],vector=v) for r,v in zip(rows,values)]
    result=await call("vector-write",dict(args,model=entry["model"],items=items))
    return dict(result,more=len(items)==size)


def schedule(call,payload,rev):
    async def run():
        try:
            cfg=settings()
            if cfg.get("provider")=="online" or not enabled(cfg["embedding"]):
                return
            for _ in range(501):
                result=await batch(call,payload["base"],dict(title=payload["title"].strip(),rev=rev))
                if not result["more"]:
                    break
        except Exception as exc:
            log.warning("Embedding pending; resume from retrieval panel (%s)",type(exc).__name__)
    task=asyncio.create_task(run())
    _jobs.add(task)
    task.add_done_callback(_jobs.discard)


async def search(call,query,base):
    warnings=[]
    try:
        cfg=settings()
    except ValueError:
        cfg={"embedding":{},"reranker":{}}
        warnings.append("模型配置无效")
    e=cfg["embedding"]
    expanded=query
    for key,value in ALIASES.items():
        if key in query and value not in expanded:
            expanded+=" "+value
    args=dict(base=base,query=expanded,encoder=fingerprint(e))
    if enabled(e):
        try:
            async with step("查询向量化") as info:
                args["vector"]=(await measured("embedding_query",embed(e,[query])))[0]
                info["detail"] = e.get("model") or "已生成查询向量"
        except ValueError:
            warnings.append("向量服务不可用，使用 BM25")
    async with step("知识检索") as info:
        rows=await measured("knowledge_hybrid",call("hybrid",args))
        method = "向量 + BM25" if "vector" in args else "BM25"
        info["detail"] = f"{method} · 返回 {len(rows)} 个候选" + (" · " + "，".join(warnings) if warnings else "")
    if rows and enabled(cfg["reranker"]):
        try:
            async with step("候选精排") as info:
                rows=await measured("reranker",rerank(cfg["reranker"],query,rows))
                info["detail"] = cfg["reranker"].get("model") or "已精排"
        except Exception:
            warnings.append("精排不可用，保留融合顺序")
    async with step("排序与去重") as info:
        mode = "无候选" if not rows else "未启用精排" if not enabled(cfg["reranker"]) else (
            "精排失败，保留融合顺序" if "精排不可用，保留融合顺序" in warnings else "已精排")
        from .specialist import prioritize
        hits = select_hits(prioritize(query, rows), warnings)
        info["detail"] = f"{mode} · 保留 {len(hits)} 个片段"
        return hits


def select_hits(rows, warnings):
    """保留原有父段优先策略及引用顺序。"""
    hits=[]
    # 同版同页的重复父段只占一个位置，优先保留排名靠前的原始引用。
    seen=set()
    unique, repeated = [], []
    for r in rows:
        body = r.get("context") or r["text"]
        key = (r["base"], r["title"], r["rev"], r["page"], body if len(body)<=6000 else r["text"])
        (repeated if key in seen else unique).append(r)
        seen.add(key)
    from .specialist import LIMIT
    from .references import location
    for r in (unique + repeated)[:LIMIT]:
        hit=dict(location=location(r,r),source=f'{r["base"]} / {r["title"]} v{r["rev"]} p{r["page"]} §{r["seq"]}',
                 text=r["text"],similarity=round(r["rrf"],6),bm25=r.get("bm25"),
                 cosine=None if r.get("distance") is None else round(1-r["distance"],4),
                 rerank=r.get("rerank"),warning="；".join(warnings))
        if r.get("context") and len(r["context"])<=6000:
            hit["context"]=r["context"]
        hits.append(hit)

    return hits
