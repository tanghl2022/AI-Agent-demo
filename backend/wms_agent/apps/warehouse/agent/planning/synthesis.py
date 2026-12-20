"""验证已取得的证据并合成答复。"""
from ...models.diagnosis import FOLLOW_UP_READS, FollowUp, OUTBOUND, specialist_for
from langgraph.runtime import Runtime
from wms_agent.observability.context import current
from .contracts import KNOWLEDGE, LABELS, VCS, CHECKS, Review, Work
from .routing import EQUIPMENT
from ..devices import IDENTIFIER
from .planner import infer


async def verify(state: Work, runtime: Runtime):
    # Pass only a finite set of evidence flags, never raw rows, IDs, prompts or simulated values.
    results = state["results"]
    if not state["analysis"]:
        return {"review": []}
    if state["fallback"] or not any(r["status"] in {"SUCCESS","PARTIAL"} for r in results.values()):
        return {"review": [], "stop_reason": "规划降级或首轮证据不足"}
    choices = ["timeline","tasks","throughput"] if EQUIPMENT.search(state["text"]) or VCS.intersection(results) else []
    choices += state["signals"]
    from ..state.observation import observations
    from .hypotheses import assess
    observed = observations(results)
    checks = assess(observed) if any(item.active_hold is not None or "SHORT" in item.triggers
                                     for item in observed.values()) else ()
    from .decision import Action
    if not choices or state.get("decision_action") in (Action.FINISH, Action.REJECT):
        return {"review":[], "checks": checks}
    # 只传压缩后的受控标志，不向复核模型重复发送用户问题、业务行或设备数据。
    allowed = list(dict.fromkeys(choices))
    facts = {key: result["status"] for key, result in results.items()}
    extra = {action.value: FOLLOW_UP_READS[action].label for action in state.get("diagnosis", {}).get("allowed", [])}
    risks = results.get("warehouse", {}).get("evidence", {}).get("flags", state["signals"])
    if len(allowed) == 1 and not extra:
        return {"review": allowed, "follow_up": FollowUp.STOP, "checks": checks}
    observed = {k: r["backlog"] for k,r in results.items() if k in FOLLOW_UP_READS and "backlog" in r}
    review = await infer(runtime.context.planner, Review,
        "按授权证据选核查顺序。仅在补查可区分积压原因时选一项，否则 none。仅双向问题需依据首查结果再决策时设 reassess=true。演练不能证明现场因果。",
        f"状态{facts} 风险{risks} 已查积压{observed} 可选核查{allowed} 可选补查{extra}")
    ordered = [k for k in review.checks if k in allowed] if review else []
    action = review.follow_up if review else FollowUp.STOP
    reason = ""
    if not extra:
        reason = "当前证据或查询范围不支持补查"
    elif review is None:
        reason = "研判不可用或超出预算"
    elif action == FollowUp.STOP:
        reason = "模型判断无需补查"
    elif action not in extra:
        reason = "拒绝计划范围外的补查"
    return {"checks": checks, "review": list(dict.fromkeys(ordered or choices))[:3],
            "reassess": bool(review and review.reassess and len(extra)>1),
            "follow_up": FollowUp.STOP if reason else action, "stop_reason": reason}


async def compose(state: Work):
    results = state["results"]
    notes = list(state["notices"])
    labels = state.get("labels", LABELS)
    meter = current.get()
    from .handover import targets as handover_targets, summary
    handover = handover_targets(state.get("text", ""))
    diagnosis = state.get("diagnosis")
    if meter is not None:
        def label(key):
            owner = specialist_for(key)
            title = "补查" + FOLLOW_UP_READS[key].label if key in FOLLOW_UP_READS and not handover else labels[key]
            return f"{owner} · {title}" if owner else title
        from .coverage import coverage
        meter["_goals"] = coverage(state)
        extra = state.get("supplemental",[])
        selection = meter.setdefault("_selection",dict(eligible=len(state["tasks"]),candidates=[]))
        selection.update(chosen=[labels[k] for k in state["tasks"] if k not in extra],
                         added=[labels[k] for k in extra],
                         stop=state.get("runtime_stop") or state.get("stop_reason") or
                              ("规划降级" if state["fallback"] else "本轮计划结束"))
        meter["_steps"] = [dict(label=label(key), status=r["status"]) for key,r in results.items()]
        if diagnosis and state.get("stop_reason"):
            meter["_steps"].append(dict(label="停止补查 · " + state["stop_reason"], status="SUCCESS"))
    if not results:
        return dict(status="CLARIFICATION_REQUIRED",answer="\n".join(notes))
    lines = ["**查询计划**　"+"、".join(labels[t] for t in state["tasks"])]
    if handover:
        lines.insert(0, summary(state))
    if state["fallback"]:
        lines.append("规划未返回有效结果，已按原文中可确认的目标查询。")
    for key, result in results.items():
        if key == KNOWLEDGE:
            continue
        prefix = "**运营补查**　" if key in FOLLOW_UP_READS and not handover else ""
        lines.append(prefix + result["answer"])
    if diagnosis:
        if state.get("semantic_goal") and not IDENTIFIER.search(state["text"]):
            lines.append("按当前仓今日记录和演练设备范围核查，未绑定具体现场设备与订单。")
        if diagnosis["findings"]:
            lines.append("**跨领域核查**\n" + "\n".join("- " + finding for finding in diagnosis["findings"]))
    if state["analysis"] and (state.get("semantic_goal") or EQUIPMENT.search(state["text"]) or VCS.intersection(results)):
        if meter is not None:
            meter["_steps"].append(dict(label="设备故障影响判断", status="INSUFFICIENT_EVIDENCE"))
        target = "出库效率" if OUTBOUND.search(state["text"]) else "仓库作业"
        notes.append(f"**影响判断**　无法判断设备故障是否影响实际{target}。演练状态不能证明现场故障，"
                     "还缺少真实故障起止时间、订单与设备任务的关联记录，以及同期作业耗时基线。")
    if state.get("checks"):
        from .hypotheses import verified_lines, Finding
        checks = state["checks"]
        verified = verified_lines(checks, results, labels)
        if verified:
            lines.append("**物料限制核查**\n" + "\n".join(verified))
        if len(verified) != len(checks) or any(c.finding == Finding.CONFLICT for c in checks):
            notes.append("部分依据未通过一致性核验，请核对同一时点的记录。")
        lines.append("仅凭物料记录不能确认具体订单受影响的原因，还需核对订单关联和当时的库存状态。")
    from .order_scope import MATERIAL_ORDERS
    for task in MATERIAL_ORDERS.values():
        if task not in results or not state["analysis"]:
            continue
        from ..state.observation import Observation
        item = Observation.from_result(task, results[task])
        if "SHORT" in item.triggers:
            lines.append("**建议**　按缺货订单核对需求和当时的可用库存，再核查关联预占的有效性。")
        elif not item.complete:
            notes.append("指定物料的单据证据不足，不能确认缺货原因。建议核对订单号、业务日期及明细权限。")
    if state["analysis"] and not state["fallback"]:
        from .evidence_gaps import gaps
        from .hypotheses import competing_lines, verify_predictions
        comparison = competing_lines(results) + verify_predictions(state.get("predictions", ()), results, labels)
        if comparison:
            lines.append("**假设对照**　" + " ".join(comparison))
        missing = gaps(results, state.get("remaining_checks", ()))
        if missing:
            lines.append("**尚缺证据**　" + "；".join(missing))
    lines.extend(notes)
    if state["review"]:
        lines.append("**建议核查顺序**\n"+"\n".join(f"{i}. {CHECKS[k]}" for i,k in enumerate(state["review"],1)))
    if KNOWLEDGE in results:
        lines.append(f"**{labels[KNOWLEDGE]}**\n" + results[KNOWLEDGE]["answer"])
    ok = [r["status"] for r in results.values()]
    status = "PARTIAL" if notes or any(x!="SUCCESS" for x in ok) else "SUCCESS"
    if not any(x in {"SUCCESS","PARTIAL"} for x in ok):
        status = "FAILED"
    if diagnosis and meter is not None:
        meter["_steps"].append(dict(label="跨领域综合诊断", status=status))
    return dict(status=status,answer="\n\n".join(lines))
