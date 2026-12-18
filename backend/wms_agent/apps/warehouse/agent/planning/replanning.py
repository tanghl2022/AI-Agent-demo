"""补齐已绑定目标，并仅在有新增证据时复核未尝试的相关能力。"""
from langgraph.runtime import Runtime
from wms_agent.config import PLANNING
from .collection import collect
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


async def review_once(state: Work, runtime: Runtime):
    """在已绑定范围内根据新观察选读，绝不从模型生成物料或单号。"""
    from ..capabilities.descriptor import DIRECTORY
    from ..capabilities.semantic import available
    from ..capabilities.search import search
    from ..capabilities.catalog import describe
    from ..state.observation import Observation
    from ..documents import STATES
    from ..order_inquiry import MATERIAL
    from .contracts import plan_contract
    from .planner import infer
    from wms_agent.security.context import principal

    if not state["analysis"] or state["fallback"] or not state["results"]:
        return {}
    from .budget import remaining, within_budget
    rounds = state.get("runtime_rounds", 0)
    if (rounds >= PLANNING.max_replans or len(state["tasks"]) >= PLANNING.max_tasks
            or remaining(state) < PLANNING.inference_seconds or not within_budget()):
        return {"runtime_stop":"复核预算不足"}
    facts = {}
    for key, result in state["results"].items():
        obs = Observation.from_result(key,result)
        if obs.matched and result.get("material_bound") and obs.states:
            facts[key] = obs.summary()
    if not facts or len(set(MATERIAL.findall(state["text"]))) != 1:
        return {"runtime_stop":"无可安全绑定的新证据"}
    states = {name for data in facts.values() for name in data["states"]}
    catalog = available(state["text"], runtime.context, principal.get())
    options = {k: label for k,label in catalog.items() if k not in state["results"] and k in DIRECTORY
               and any(STATES[s] in states for s in DIRECTORY[k].investigates)}
    if not options:
        return {"runtime_stop":"无未核查的相关能力"}
    for key in state.get("supplemental", ()):
        result = state["results"].get(key, {})
        if result.get("active_hold") is True and result["status"] == "SUCCESS":
            facts[key] = Observation.from_result(key, result).summary()
    shortlist = search(state["text"],options,record=False)
    proposal = await infer(runtime.context.planner,plan_contract([*shortlist,"stop"]),
        "依据已核验状态选择必要补查，已足够或不确定仅选 stop。不得生成参数，analysis=false。",
        f"状态 {facts}，可选 {describe(shortlist)}")
    if not proposal or "stop" in proposal.tasks:
        return {"runtime_stop":"模型选择停止" if proposal else "预算不足或复核计划无效"}
    keys = list(dict.fromkeys(proposal.tasks))
    if len(keys)+len(state["tasks"]) > PLANNING.max_tasks or remaining(state) <= 0:
        return {"runtime_stop":"任务预算不足"}
    labels = {**state["labels"], **shortlist}
    extra = await collect({**state,"labels":labels,"tasks":keys},runtime)
    progress = any(r["status"] == "SUCCESS" and r.get("active_hold") is True
                   for r in extra["results"].values())
    more = bool(options.keys() - set(keys))
    resume = progress and more and rounds + 1 < PLANNING.max_replans
    stop = ("相关能力已核查" if not more else "没有新的可追查证据" if not progress
            else "已达到复核轮数上限")
    return dict(labels=labels, tasks=state["tasks"]+keys,
                expected=[*state.get("expected",state["tasks"]),*keys],
                supplemental=[*state.get("supplemental",[]),*keys],
                results={**state["results"],**extra["results"]},
                signals=state["signals"]+extra["signals"], runtime_rounds=rounds + 1,
                review_progress=resume, runtime_stop="" if resume else stop)
