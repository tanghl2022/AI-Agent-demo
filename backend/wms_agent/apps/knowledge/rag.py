"""Knowledge center. No model tools, no embedding requests and no shared corpus cache."""
import asyncio
from time import perf_counter
import base64
import json
import re
import os
from wms_agent.apps.knowledge.local_retrieval import encoder_id, local_vectors
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from typing import Protocol
from wms_agent.apps.knowledge.index import Chunk, Index, cosine, pages, terms
from wms_agent.apps.knowledge.splitting import split
from . import semantic
from .references import location
from .diagnostics import step, evidence, mark_sources


def ingest(payload):
    try:
        suffix = Path(payload["filename"]).suffix.lower()
        if suffix not in {".pdf", ".docx", ".txt", ".md"} or len(payload["content"]) > 5_600_000:
            raise ValueError
        raw = base64.b64decode(payload["content"], validate=True)
        if len(raw) > 4 * 1024**2:
            raise ValueError
        chunks = []
        with TemporaryDirectory() as folder:
            path = Path(folder) / ("source" + suffix)
            path.write_bytes(raw)
            if suffix == ".docx":
                with ZipFile(path) as z:
                    if sum(f.file_size for f in z.infolist()) > 20_000_000:
                        raise ValueError
            source = list(pages(path))
    except Exception as exc:
        raise ValueError("无法解析文档，请检查格式、可提取文字、4 MB 和 500 片上限") from exc
    return dict(prepare(payload,source), filename=Path(payload["filename"]).name, original=payload["content"])


def prepare(payload,source):
    legacy=dict(mode="fixed",size=480,overlap=60,parent=0,qa=False,tables=False,paragraphs=False)
    chunks,settings=split(source,payload.get("config",legacy))
    return dict(base=payload["base"],title=payload["title"],chunks=chunks,pages=source,config=settings)


def rank(rows, query):
    index = Index()
    docs = index.partitions["current"] = []
    saved = []
    contexts = {}
    locations = {}
    for row in rows:
        saved.extend(row.get("vectors") or [None] * len(row["chunks"]))
        for item in row["chunks"]:
            citation = (f'{row["base"]} / {row["title"]} v{row["rev"]} '
                        f'p{item["page"]} §{item["seq"]}')
            value = row["title"] + " " + item.get("section","") + " " + item["text"]
            docs.append(Chunk(citation, item["text"], terms(value), terms(value, True)))
            locations[id(docs[-1])] = location(row,item)
            if item.get("parent"):
                contexts[id(docs[-1])] = (row,item)
    if not docs:
        return []
    engine = local_vectors()
    from .specialist import prioritize, LIMIT, target
    ranked = index.search("current", query, 20 if engine or target(query) else LIMIT)
    if engine:
        ranked = engine.search(docs, query, ranked, saved if any(saved) else None)
    vector = terms(query, True)
    hits=[]
    for c in ranked:
        hit=dict(location=locations.get(id(c)),source=c.citation,text=c.text,similarity=round(cosine(vector,c.vector),4))
        if id(c) in contexts:
            row,item=contexts[id(c)]
            siblings=[s for s in row["chunks"] if s.get("parent")==item["parent"] and s.get("enabled",True)]
            body="\n".join(s["text"] for s in siblings)
            hit["context"]=body if len(body)<=6000 else c.text
        hits.append(hit)
    return prioritize(query, hits)[:LIMIT]


class KnowledgePort(Protocol):
    async def call(self, action: str, payload: dict): ...


class KnowledgeCenter:
    def __init__(self, gateway: KnowledgePort | None, model):
        self.gateway, self.model = gateway, model

    async def call(self, action, payload):
        if self.gateway is None:
            raise RuntimeError("未配置知识服务")
        return await self.gateway.call(action, payload)

    def models(self):
        primary = getattr(self.model, "model_name", "")
        extra = os.getenv("WMS_RAG_MODELS", "").split(",")
        return list(dict.fromkeys(x.strip() for x in [primary, *extra] if x.strip()))

    async def administer(self, action, payload):
        if action == "parameters":
            cfg = semantic.settings() if semantic.active() else {}
            entry = cfg.get("embedding", {})
            rerank = cfg.get("reranker", {})
            return {"检索方式": "pgvector + BM25" if semantic.active() and semantic.enabled(entry) else "关键词 / 兼容模式",
                    "向量服务": cfg.get("provider", "legacy"),
                    "向量模型": entry["model"] if semantic.enabled(entry) else "未配置",
                    "精排模型": rerank["model"] if semantic.enabled(rerank) else "未配置",
                    "批量上限": entry.get("batchSize", 8), "模型超时（秒）": entry.get("timeoutSeconds", 60),
                    "评测样例上限": 30, "检索返回上限": 3}
        if action == "configure":
            if payload.get("model") not in self.models() or not isinstance(payload.get("guidance"), str):
                raise ValueError("请选择允许的模型并填写回答要求")
            await self.call("configure", payload)
        elif action == "evaluate":
            cases = payload.get("cases")
            if not isinstance(cases, list) or not 1 <= len(cases) <= 30:
                raise ValueError("请提供 1 到 30 个检索样例")
            for case in cases:
                if not isinstance(case, dict) or not all(isinstance(case.get(k), str)
                        and 1 <= len(case[k].strip()) <= 300 for k in ("query", "expected")):
                    raise ValueError("每条样例都需要问题和预期原文")
            start = perf_counter()
            rows = None if semantic.active() else await self.call("corpus", {"encoder": encoder_id()})
            by_query, ranks = {}, []
            for case in cases:
                query = case["query"].strip()
                if query not in by_query:
                    hits = (await semantic.search(self.call, query, "") if rows is None
                            else await asyncio.to_thread(rank, rows, query))
                    by_query[query] = [hit["text"] for hit in hits[:3]]
                ranks.append(next((i for i, text in enumerate(by_query[query], 1)
                                   if case["expected"].strip() in text), 0))
            elapsed = round((perf_counter() - start) * 1000)
            details = list(map(bool, ranks))
            await self.call("evaluate", dict(hits=sum(details), count=len(details)))
            return dict(results=details, ranks=ranks, elapsedMs=elapsed, queries=len(by_query))
        elif action != "settings":
            raise ValueError("不支持的操作")
        return dict(models=self.models(), policies=await self.call("policies", {}),
                    scores=await self.call("scores", {}))

    async def build_index(self, base):
        if semantic.active():
            return await semantic.batch(self.call,base)
        if not isinstance(base, str) or not base.strip() or not encoder_id():
            raise ValueError("请选择知识库并配置本地向量模型")
        engine = await asyncio.to_thread(local_vectors)
        rows = await self.call("corpus", {"base": base})
        count = 0
        for doc in rows:
            if not doc["chunks"]:
                continue
            vectors = await asyncio.to_thread(engine.encode_document, doc["chunks"])
            await self.call("index", dict(base=base, title=doc["title"], rev=doc["rev"],
                                          encoder=encoder_id(), vectors=vectors))
            count += len(vectors)
        return {"indexed": count}

    async def search(self, query, base="", kind="test"):
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300:
            raise ValueError("请输入 1 至 300 字的问题")
        hybrid = semantic.active()
        if hybrid:
            hits=await semantic.search(self.call,query.strip(),base)
        else:
            async with step("知识检索") as info:
                rows = await self.call("corpus", {"base": base, "encoder": encoder_id()})
                hits = await asyncio.to_thread(rank, rows, query.strip())
                info["detail"] = f"本地排序 · 授权文档 {len(rows)} 份 · 保留 {len(hits)} 个片段"
        if kind == "answer":
            async with step("知识证据") as info:
                info["detail"] = f"当前授权范围 · 选取 {len(hits)} 个片段" if hits else "未命中已发布知识，停止生成"
        async with step("记录检索") as info:
            await self.call("record", dict(kind=kind, hits=len(hits)))
            info["detail"] = f"已记录 {len(hits)} 个命中"
        if kind == "answer":
            evidence(hits, hybrid)
        return hits

    async def answer(self, question):
        from .specialist import collect
        hits, related = await collect(self.search, question, semantic.active())
        return await self.generate(question, hits, related)

    async def generate(self, question, hits, related=None, *, observations=None):
        """复用已经授权的片段，联合分析只接收受控业务摘要。"""
        from .answer import PROMPT, Status, finish, parse
        if related == "":
            return finish(Status.NEED_CLARIFICATION,
                          "检索到的资料未注明所问岗位[1]。请补充具体业务环节或制度名称。", hits, {1})
        if related:
            followup = f"{related}的操作流程是什么？"
            return finish(Status.NEED_CLARIFICATION,
                          f"找到与{related}相关的资料[1]，尚不能确认两个岗位的职责相同。你要查询的是{related}吗？",
                          hits, {1}, followup)
        if not hits:
            return finish(Status.NO_EVIDENCE, "当前仓库未检索到相关的已发布知识，请补充业务场景或制度名称。", hits)
        sources = "\n".join(f'[{i}] {h["source"]}\n{h.get("context",h["text"])}' for i, h in enumerate(hits, 1))
        try:
            prompt = PROMPT
            model = self.model
            if self.gateway is not None:
                async with step("回答策略") as info:
                    policies = await self.call("policy", {})
                    info["detail"] = "使用已配置策略" if policies else "使用默认策略"
                if policies:
                    active = policies[0]
                    if active["model"] not in self.models():
                        async with step("原文回退") as info:
                            info["detail"] = "模型停用，未发起生成"
                        return finish(Status.DEGRADED, "原模型已停用，以下为检索原文。", hits)
                    model = model.bind(model=active["model"])
                    prompt = "回答风格要求：" + active["guidance"] + "\n以下规则始终优先：" + prompt
            payload = dict(question=question, sources=sources)
            if observations is not None:
                from .answer import JOINT
                prompt += JOINT
                payload["observations"] = observations
            data = json.dumps(payload, ensure_ascii=False)
            from wms_agent.observability.context import stage
            async with step("生成知识回答") as info:
                with stage("knowledge"):
                    answer = (await model.ainvoke([("system", prompt), ("human", data)])).content
                mark_sources()
                info["detail"] = f"提交 {len(hits)} 个片段"
            async with step("引用编号核对") as info:
                status, answer, refs = parse(answer, len(hits))
                info["detail"] = f"回答引用 {len(refs)} 个来源，编号有效"
            return finish(status, answer, hits, refs)
        except Exception as exc:
            async with step("原文回退") as info:
                info["detail"] = "模型或引用未通过，展示检索原文"
            reason = "模型鉴权失败" if getattr(exc, "status_code", None) == 401 or type(exc).__name__ == "OpenAIAuthenticationError" else "未获得带有效引用的模型回答"
            return finish(Status.DEGRADED, reason + "，以下为检索原文。", hits)
