"""构造模型调用器，控制预算并校验任务计划。"""
import asyncio
from time import monotonic
from .budget import within_budget
import re
from wms_agent.config import PLANNING
from langgraph.runtime import Runtime
from wms_agent.observability.context import measured, stage
from .contracts import LABELS, VCS, Plan, Review, Work, plan_contract
from .routing import IMPACT, candidates
from wms_agent.security.context import principal
from ..capabilities.catalog import extend_choices, describe


def create_planner(model):
    # One request per stage, no SDK retries or unbounded thinking.
    llm = model.model_copy(update={
        "extra_body": {**(model.extra_body or {}), "thinking":{"type":"disabled"}},
        "temperature": 0, "reasoning_effort": None, "max_tokens": PLANNING.max_output_tokens, "max_retries": 0,
    })
    review = llm.with_structured_output(Review, method="function_calling")

    async def invoke(schema, prompt, question):
        node = review if schema is Review else llm.with_structured_output(schema, method="function_calling")
        return await node.ainvoke([("system",prompt),("human",question)])
    return invoke


async def infer(reader, schema, prompt, question, *, review=None):
    name = "planning" if issubclass(schema, Plan) else "reasoning"
    if not reader or not within_budget(review=review):
        return None
    try:
        with stage(name):
            result = await measured(name, asyncio.wait_for(reader(schema, prompt, question), PLANNING.inference_seconds))
            return schema.model_validate(result.model_dump() if isinstance(result, Plan) else result)
    except Exception:
        # Tool outputs and exception payloads must never become instructions.
        return None


async def plan(state: Work, runtime: Runtime):
    """在任何读取发生之前统一检查快捷和语义计划。"""
    from .contracts import ExecutionPlan
    try:
        deadline = monotonic()+PLANNING.runtime_seconds
        plan_data = ExecutionPlan.model_validate(await propose(state, runtime)).validated()
        from .routing import omitted
        from .order_scope import MATERIAL_ORDERS
        blocked = omitted(state)
        blocked.update(alias for key, alias in MATERIAL_ORDERS.items() if key in blocked)
        if blocked.intersection(plan_data["tasks"] + plan_data["deferred"]):
            raise ValueError("计划包含明确排除的目标")
        return dict(plan_data,deadline=deadline)
    except ValueError:
        return dict(tasks=[], analysis=False, fallback=False, notices=["计划与可用能力不符，请明确查询范围。"])


async def propose(state: Work, runtime: Runtime):
    text, access = state["text"], runtime.context
    from .handover import targets as handover_targets, prepare
    checks = handover_targets(text)
    if checks:
        return prepare(checks, access, principal.get())
    semantic_goal = state.get("semantic_goal")
    choices, required, notes = candidates(text, access, semantic_goal)
    targets = state.get("targets")
    from .conditional import conditional, split, business_targets
    if conditional(text) and not targets:
        return dict(tasks=[], analysis=False, fallback=False, notices=["请先说明查询条件。"])
    if targets:
        targets = business_targets(text, targets, state.get("draft", {}))
        from ..capabilities.semantic import select_targets
        from .routing import omitted
        blocked = omitted(state)
        required = [key for key in required if key not in blocked]
        draft = dict(state.get("draft") or {})
        draft.pop("exclusions", None)
        condition = draft.pop("anomaly_condition", None)
        if condition and condition not in text:
            raise ValueError("调查条件没有原文依据")
        selected = None if notes else await select_targets(text, targets, access, principal.get(), draft,
                                                            blocked=blocked)
        if not selected or not set(required).issubset(selected[0].tasks):
            return dict(tasks=[], analysis=False, fallback=False,
                        notices=notes or ["未能逐项确认查询目标，请分别说明需要的单据、物料或设备。"])
        proposal, labels = selected
        investigate = state.get("draft", {}).get("analysis", False)
        branch = split(text, targets, proposal.tasks, investigate)
        if branch is None:
            return dict(tasks=[], analysis=False, fallback=False, notices=["请明确一个运营条件和需要补查的目标。"])
        # select_targets 已验证一对多目标使用同一物料范围。
        cues = targets * len(proposal.tasks) if len(targets) == 1 else targets
        scopes = dict(zip(proposal.tasks, cues))
        tasks = list(proposal.tasks)
        if not branch and investigate:
            from .order_scope import complete_order_evidence
            complete_order_evidence(text, tasks, scopes, labels)
        from ..state.goal import Goal
        goals = tuple(Goal(key, cue) for key, cue in scopes.items())
        return dict({"tasks": tasks, **branch}, scopes=scopes, labels=labels, objectives=goals,
                    unfinished=proposal.unfinished,
                    analysis=investigate or proposal.analysis or bool(IMPACT.search(text)), fallback=False, notices=[])
    pair = state.get("material_pair", False)
    from .contracts import KNOWLEDGE
    from .policy import mixed
    if mixed(text):
        pair = False
    if pair:
        # 仍经过 candidates 的范围、写入、身份约束；证据不完整就澄清。
        if notes or not access.investigation or any(k not in {"stock","locations"} for k in choices):
            return dict(tasks=[], analysis=False, fallback=False, notices=notes or ["请明确物料数量与存放位置。"])
        if state.get("objectives"):
            keys = [goal.key for goal in state["objectives"]]
            return dict(tasks=keys, labels={k: LABELS[k] for k in keys}, analysis=False,
                        fallback=False, notices=[])
        choices, required = ["stock","locations"], []
    extensions = {}
    if choices and not semantic_goal and not pair:
        extensions = extend_choices(text, access, principal.get(), choices, notes)
        if mixed(text) and KNOWLEDGE not in choices:
            notes.append("当前未启用知识检索，未核实制度依据。")

    if not choices:
        return dict(tasks=[], analysis=False, fallback=False, notices=notes or ["请明确需要查询的业务范围。"])
    if semantic_goal:
        # 意图模型已联合给出目标，复用通过范围校验的计划，避免再次拆句。
        return dict(tasks=required, analysis=True, fallback=False, notices=notes)
    catalog = {key:extensions[key].label if key in extensions else LABELS[key] for key in choices}
    from ..capabilities.search import search
    catalog = search(text, catalog, [*required, *extensions])
    choices = list(catalog)
    proposal = await infer(access.planner, plan_contract(catalog),
        f"逐项覆盖用户明确要求的查询，tasks 只填下列字典的键，不能填中文标签。候选 {describe(catalog)}。"
        "同时要求实时事实与制度时分别选择业务和知识能力，询问审批要求只读。"
        "仓库概览包含今日收发与缺货汇总，只有需要订单明细才选订单。设备全为演练。"
        "设备概览已含告警，仅查告警可单独选 alarms。需因果或对比分析时 analysis=true。"
        "不生成参数、指令或用户未要求的查询。", text)
    fallback = proposal is None or not set(proposal.tasks).issubset(choices)
    tasks = list(dict.fromkeys(([] if fallback else proposal.tasks) + required))
    # 无规划器的离线部署仅兼容旧版明确混合查询。有效模型计划优先。
    if access.planner is None and mixed(text) and KNOWLEDGE in choices:
        tasks.append(KNOWLEDGE)
    if pair and not tasks:
        return dict(tasks=[], analysis=False, fallback=fallback, notices=["请确认是否同时查询该物料的库存与库位。"])
    if extensions and not extensions.keys() <= set(tasks):
        notes.append("计划未覆盖全部扩展查询，请单独查询遗漏的记录。")
    if "devices" in choices and not VCS.intersection(tasks):
        tasks.append("alarms" if re.search("告警|故障|报警", text) else "devices")
    if "warehouse" in choices and not any(t not in VCS for t in tasks):
        tasks.append("warehouse")
    if "devices" in tasks and "alarms" in tasks:
        tasks.remove("alarms")
    if len(tasks) > PLANNING.max_tasks:
        return dict(tasks=[],analysis=False,fallback=False,notices=[f"任务超过 {PLANNING.max_tasks} 项，请分两次查询。"])
    analysis = bool(IMPACT.search(text) or (not fallback and proposal.analysis))
    return dict(tasks=tasks, labels=catalog, analysis=analysis, fallback=fallback, notices=notes,
                expected=choices if pair else tasks)
