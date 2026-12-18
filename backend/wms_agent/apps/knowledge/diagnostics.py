"""只在聊天请求内采集检索诊断。阶段事件不携带查询、原文、向量或异常。"""
from contextlib import asynccontextmanager
from contextvars import ContextVar
from time import perf_counter
from math import isfinite
from wms_agent.security.publication import public

PREVIEW_LENGTH = 160
active_trace = ContextVar("retrieval_trace", default=None)


class RetrievalTrace:
    """每次 SSE 请求单独创建，不写入监控库和会话记忆。"""
    def __init__(self, emit):
        self.answer = None
        self.emit = emit
        self.steps = []
        self.sources = []

    def attach(self, summary):
        if self.answer:
            summary["knowledgeAnswer"] = {**self.answer, "citations": [s["index"] for s in self.sources if s["cited"]]}
        if self.steps:
            summary["card"] = {"version":1, "type":"execution"}
            execution = summary.setdefault("execution", dict(calls=0, tools=0, tokens=0, missing=1, steps=[]))
            execution["knowledge"] = dict(stages=self.steps, sources=self.sources)
        return summary


@asynccontextmanager
async def step(label):
    """确保失败路径也有终态，只公开预设诊断信息。"""
    trace = active_trace.get()
    info = dict(label=label, detail="", ok=True)
    if trace is None:
        yield info
        return
    await trace.emit(True, info)
    start = perf_counter()
    try:
        yield info
    except Exception:
        info.update(ok=False, detail="阶段失败，未取得有效结果")
        raise
    finally:
        info["ms"] = round(1000*(perf_counter()-start))
        trace.steps.append(info)
        await trace.emit(False, info)


def evidence(hits, hybrid):
    """预览与回答使用相同的上下文。先脱敏再截断，融合分与余弦分分别标记。"""
    trace = active_trace.get()
    if trace is None:
        return
    trace.sources = []
    for index, hit in enumerate(hits, 1):
        body = public(hit.get("context") or hit["text"])
        names = {"similarity":"RRF" if hybrid else "词项余弦", "bm25":"BM25",
                 "cosine":"向量余弦", "rerank":"精排"}
        scores = {name:hit[key] for key,name in names.items()
                  if type(hit.get(key)) in (float,int) and isfinite(hit[key])}
        chunk = public(hit["text"])
        expanded = body != chunk
        trace.sources.append(dict(index=index, source=public(hit["source"]), scores=scores,
                                  expanded=expanded, chunk=chunk[:PREVIEW_LENGTH] if expanded else "",
                                  chunkChars=len(chunk),
                                  chars=len(body), preview=body[:PREVIEW_LENGTH], sent=False, cited=False))


def mark_sources(refs=None):
    trace = active_trace.get()
    if trace is not None:
        for row in trace.sources:
            if refs is None:
                row["sent"] = True
            else:
                row["cited"] = row["index"] in refs
