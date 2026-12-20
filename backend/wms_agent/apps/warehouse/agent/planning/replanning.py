"""补齐已绑定目标，并仅在有新增证据时复核未尝试的相关能力。"""
from langgraph.runtime import Runtime
from wms_agent.config import PLANNING
from .collection import collect
from .budget import review_capacity, remaining
from .contracts import Work
from .coverage import coverage


async def fill_gaps(state: Work, runtime: Runtime):
    missing = [row["capability"] for row in coverage(state)
               if not row["covered"] and row["capability"] not in state["results"]]
    if not missing or len(missing) + len(state["tasks"]) > PLANNING.max_tasks:
        return {}
    extra = await collect({**state, "tasks": missing}, runtime)
    return dict(tasks=state["tasks"] + missing, supplemental=missing,
                results={**state["results"], **extra["results"]},
                signals=state["signals"] + extra["signals"])


async def reconsider_evidence(state: Work, runtime: Runtime):
    """每次进入先清除上轮继续标志，所有提前停止路径均退出回路。"""
    return {"review_progress": False, **await review_once(state, runtime)}


def review_context(observed, shortlist, *, facts=None, state=None, actions=()):
    """仅投影完整观察，保留原状态名称与能力键；本地调查标志不进入提示词。"""
    import json
    if facts is None:
        from .investigation_guides import material_guide
        facts = material_guide(observed, {}).facts
    frame = {"已核验": facts, "可选": shortlist}
    if state is not None:
        # 只展示静态能力标签，排除补查任务和动态工具说明。
        from .contracts import LABELS
        extra = state.get("supplemental", ())
        frame["原目标"] = [LABELS[key] for key in state.get("expected", state["tasks"])
                          if key in LABELS and key not in extra]
        from .evidence_gaps import gaps
        from .hypotheses import compare
        frame["假设核验"] = compare(state["results"])
        if state.get("predictions"):
            from .hypotheses import verify_predictions
            frame["上轮预测"] = verify_predictions(state["predictions"], state["results"], state["labels"])
        frame["证据缺口"] = gaps(state["results"], actions)
        frame["目标进度"] = {row["capability"]: row["progress"] for row in coverage(state)
                            if row["capability"] in LABELS}
        if state.get("recovery_pending"):
            frame["恢复约束"] = "上一方向暂不可用，限选其他独立目标或停止，不能替代缺失证据。"
        frame["剩余动作数"] = PLANNING.max_tasks - len(state["tasks"])
        frame["剩余轮数含本轮"] = review_capacity(state)
    return json.dumps(frame, ensure_ascii=False, separators=(",", ":"))


async def review_once(state: Work, runtime: Runtime):
    """在已绑定范围内根据新观察选读，绝不从模型生成物料或单号。"""
    from .investigation_guides import guide_for
    from ...models.diagnosis import FOLLOW_UP_READS
    from ..capabilities.semantic import available
    from ..state.observation import observations
    from .hypotheses import forecast_contract, prediction_groups
    from .planner import infer
    from wms_agent.security.context import principal

    if not state["analysis"] or state["fallback"] or not state["results"]:
        return {}
    rounds = state.get("runtime_rounds", 0)
    if not review_capacity(state):
        return {"runtime_stop":"复核预算不足"}
    observed = observations(state["results"])
    catalog = available(state["text"], runtime.context, principal.get())
    guide = guide_for(state, observed, catalog)
    if not guide or not guide.facts:
        return {"runtime_stop":"无可安全绑定的新证据"}
    if not guide.options:
        return {"runtime_stop":"无未核查的相关能力"}
    from .investigation_skills import catalog as local_catalog, discover_methods, decision_prompt
    read_snapshot = getattr(runtime.context, "skill_snapshot", None)
    try:
        snapshot = await read_snapshot() if read_snapshot else local_catalog()
    except Exception:
        return {"runtime_stop": "调查方法版本不可用"}
    shortlist, options = discover_methods(guide.options, state["text"] + " " + str(guide.facts), snapshot)
    prompt = decision_prompt(options, state["text"])
    methods = {key: shortlist[item.action] for key, item in options.items()}
    if not prompt:
        return {"runtime_stop": "调查方法不可用"}
    proposal = await infer(runtime.context.planner, forecast_contract(methods, options), prompt,
        review_context(observed, methods, facts=guide.facts, state=state, actions=shortlist), review=state)
    from .decision import Action, decide
    decision = decide(proposal.tasks if proposal else (), {key: s.action for key, s in options.items()}, state)
    if decision.action != Action.READ:
        return {"decision_action": decision.action, "remaining_checks": list(shortlist), "runtime_stop": decision.reason}
    keys = list(decision.keys)
    if remaining(state) <= 0:
        return {"runtime_stop": "复核已超时"}
    labels = {**state["labels"], **shortlist}
    scopes = dict(state.get("scopes", {}))
    # 仅为本轮由证据开放且通过动态枚举校验的运营动作绑定读取器。
    scopes.update({key: shortlist[key] for key in keys if key in FOLLOW_UP_READS})
    extra = await collect({**state,"labels":labels,"tasks":keys,"scopes":scopes},runtime)
    combined = {**state["results"], **extra["results"]}
    updated = guide_for({**state, "results": combined}, observations(combined), catalog)
    progress = bool(updated and updated.facts != guide.facts)
    more = bool(updated and updated.options)
    # 故障不是新增证据。只在已授权的其他收发方向上给一次重新选择机会。
    recover = (not progress and not state.get("recovery_used") and more
               and all(key in FOLLOW_UP_READS and extra["results"][key].get("temporary") for key in keys)
               and all(key in FOLLOW_UP_READS for key in updated.options))
    resume = (progress or recover) and more and bool(review_capacity(
        {**state, "tasks": state["tasks"] + keys, "runtime_rounds": rounds + 1,
         "review_progress": progress, "recovery_pending": recover}))
    stop = ("相关能力已核查" if not more else "没有新的可追查证据" if not progress
            else "复核预算不足")
    forecasts = list(state.get("predictions", ()))
    forecasts.extend(prediction_groups(proposal, keys))
    return dict(recovery_pending=bool(resume and recover),
                recovery_used=bool(state.get("recovery_used") or recover), predictions=forecasts, remaining_checks=list(updated.options) if updated else [],
                labels=labels, tasks=state["tasks"]+keys,
                expected=[*state.get("expected",state["tasks"]),*keys],
                supplemental=[*state.get("supplemental",[]),*keys],
                results=combined,
                signals=state["signals"]+extra["signals"], runtime_rounds=rounds + 1,
                review_progress=resume, runtime_stop="" if resume else stop)
