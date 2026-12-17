"""验证已取得的证据并合成答复。"""
import re
from langgraph.runtime import Runtime
from wms_agent.observability.context import current
from .contracts import LABELS, VCS, CHECKS, Review, Work
from .routing import EQUIPMENT
from .planner import infer


async def verify(state: Work, runtime: Runtime):
    # Pass only a finite set of evidence flags, never raw rows, IDs, prompts or simulated values.
    results = state["results"]
    if state["fallback"] or not state["analysis"] or not any(r["status"] in {"SUCCESS","PARTIAL"} for r in results.values()):
        return {"review":[]}
    choices = ["timeline","tasks","throughput"] if EQUIPMENT.search(state["text"]) or VCS.intersection(results) else []
    choices += state["signals"]
    if not choices:
        return {"review":[]}
    allowed = {key:CHECKS[key] for key in choices}
    facts = {k:r["status"] for k,r in results.items()}
    review = await infer(runtime.context.planner, Review,
        "你负责按证据和缺口选择下一步核查顺序。仅选可用建议，最多三条。"
        "设备来自演练，无法证明现场因果。优先可验证的真实业务风险。",
        f"读取状态 {facts}，已发现的业务风险类别 {state['signals']}，可选核查项 {allowed}")
    ordered = [k for k in review.checks if k in allowed] if review else []
    return {"review":list(dict.fromkeys(ordered or choices))[:3]}


async def compose(state: Work):
    results = state["results"]
    notes = list(state["notices"])
    meter = current.get()
    if meter is not None:
        meter["_steps"] = [dict(label=LABELS[key], status=r["status"]) for key,r in results.items()]
    if not results:
        return dict(status="CLARIFICATION_REQUIRED",answer="\n".join(notes))
    lines = ["**查询计划**　"+"、".join(LABELS[t] for t in state["tasks"])]
    if state["fallback"]:
        lines.append("规划未返回有效结果，已按原文中可确认的目标查询。")
    lines.extend(r["answer"] for r in results.values())
    if state["analysis"] and (EQUIPMENT.search(state["text"]) or VCS.intersection(results)):
        if meter is not None:
            meter["_steps"].append(dict(label="设备故障影响判断", status="INSUFFICIENT_EVIDENCE"))
        target = "出库效率" if re.search("出库|发货",state["text"]) else "仓库作业"
        notes.append(f"**影响判断**　无法判断设备故障是否影响实际{target}。演练状态不能证明现场故障，"
                     "还缺少真实故障起止时间、订单与设备任务的关联记录，以及同期作业耗时基线。")
    lines.extend(notes)
    if state["review"]:
        lines.append("**建议核查顺序**\n"+"\n".join(f"{i}. {CHECKS[k]}" for i,k in enumerate(state["review"],1)))
    ok = [r["status"] for r in results.values()]
    status = "PARTIAL" if notes or any(x!="SUCCESS" for x in ok) else "SUCCESS"
    if not any(x in {"SUCCESS","PARTIAL"} for x in ok):
        status = "FAILED"
    return dict(status=status,answer="\n\n".join(lines))
