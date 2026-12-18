"""并行检索后合并证据。只在本轮持有文档，不把单号和业务行发给模型。"""
import asyncio
import re
from wms_agent.config import PLANNING
from wms_agent.apps.knowledge import semantic
from wms_agent.apps.knowledge.answer import Status, result_status, finish
from wms_agent.apps.knowledge.diagnostics import evidence, step
from wms_agent.apps.knowledge.specialist import LIMIT, collect, target
from .contracts import KNOWLEDGE, LABELS
from .planner import within_budget


SPECIAL_DOMAINS = ("现金", "箱包", "金库")
SHORTAGE = re.compile("缺货|库存不足|缺库存")


def scoped_hits(text, hits):
    """普通缺货订单不能沿用专门的现金与箱包审批制度。"""
    if not SHORTAGE.search(text) or any(term in text for term in SPECIAL_DOMAINS):
        return hits
    return [h for h in hits if not any(
        term in h["source"] + (h.get("context") or h["text"]) for term in SPECIAL_DOMAINS)]


def supervisor(text, hits):
    return "主管审批" in text and not any(
        re.search(r"主管.{0,6}审批|审批人.{0,6}主管", h.get("context") or h["text"]) for h in hits)


async def retrieve(rag, text):
    """缺少所问的主管依据时定向补查，岗位改写与审批补查共享一次机会。"""
    if not within_budget():
        return dict(status="PARTIAL", answer="已达到模型预算，未检索制度。")
    hits, related = await collect(rag.search, text, semantic.active())
    hits = scoped_hits(text, hits)
    if supervisor(text, hits) and not target(text) and within_budget(reserve=1):
        async with step("补查审批依据") as info:
            topic = re.split("[，,。？?；;]", text)[0]
            query = topic + " 主管审批条件 适用范围"
            try:
                extra = await rag.search(query, kind="answer")
            except PermissionError:
                raise
            except Exception:
                extra = []
                info["ok"] = False
            unique = {}
            for hit in [*hits, *scoped_hits(text, extra)]:
                unique.setdefault(hit.get("context") or hit["text"], hit)
            hits = list(unique.values())
            hits.sort(key=lambda h: supervisor(text, [h]))
            hits = hits[:LIMIT]
            info["detail"] = f"合并后保留 {len(hits)} 个片段"
    evidence(hits, semantic.active())
    return dict(status="SUCCESS",answer="已检索制度",hits=hits,related=related)


async def reconcile(results, access, text, previous):
    """失败时仍交付独立的业务结果。原文仅保留在本次回答内。"""
    item = results.get(KNOWLEDGE)
    if not item or "hits" not in item:
        return
    hits = item.pop("hits")
    related = item.pop("related")
    from ..state.observation import Observation
    observations = {
        LABELS[k]: Observation.from_result(k,v).summary()
        for k, v in {**previous, **results}.items() if k in LABELS and k != KNOWLEDGE
    }
    token = result_status.set(None)
    try:
        if hits and not within_budget():
            answer = finish(Status.DEGRADED,"预算不足，以下为检索原文。",hits)
        else:
            async with asyncio.timeout(PLANNING.task_seconds):
                answer = await access.rag.generate(text,hits,related,observations=observations)
        complete = result_status.get() == Status.ANSWERED
        if "主管审批" in text:
            # 未接入逐单审批条件校验，制度相关性不等于审批结论。
            complete = False
        if supervisor(text,hits):
            body, sep, sources = answer.partition("\n\n参考资料\n")
            body = "未找到主管审批的明确条件，无法逐单判定。\n" + body
            answer = body + sep + sources
            complete = False
        item.update(answer=answer,status="SUCCESS" if complete else "PARTIAL")
    except Exception:
        item.update(answer="制度核对暂不可用，不能推断审批要求。",status="FAILED")
    finally:
        result_status.reset(token)
