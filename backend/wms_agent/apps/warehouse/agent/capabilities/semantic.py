"""让已有规划模型从本轮可用目录选择能力。模型不接收工具声明、凭证或参数。"""
from ..order_inquiry import MATERIAL
from ..devices import IDENTIFIER
from .catalog import bind_tools, describe, BUILTINS
from ...models.diagnosis import MIN_DIAGNOSIS_CONFIDENCE, MAX_CUE_LENGTH
from wms_agent.config import PLANNING


def grounded_targets(text, targets, confidence, *, investigate=False):
    """目标必须来自不同原文位置，不能用重复或模型改写的句子扩展查询。"""
    minimum = 1 if investigate else 2
    if confidence < MIN_DIAGNOSIS_CONFIDENCE or not minimum <= len(targets) <= PLANNING.max_tasks:
        return []
    if targets != sorted(targets, key=text.find):
        return []
    occupied = set()
    for cue in targets:
        start = text.find(cue)
        if start < 0 or not 2 <= len(cue.strip()) <= MAX_CUE_LENGTH or MATERIAL.fullmatch(cue):
            return []
        span = range(start, start + len(cue))
        if occupied.intersection(span):
            return []
        occupied.update(span)
    return targets


def available(text, access, who):
    """通过范围检查后再按依赖和原文实体绑定，枚举以本地标签为准。"""
    from ..planning.contracts import LABELS
    codes = set(MATERIAL.findall(text))
    if (not who or not who.get("warehouse") or len(codes) > 1 or IDENTIFIER.search(text)
            or ("permissions" in who and "inventory:read" not in who["permissions"])):
        return {}
    from .descriptor import DIRECTORY
    catalog = {key: spec.label for key,spec in DIRECTORY.items()
               if key not in BUILTINS and getattr(access,spec.provider,None)
               and (not spec.requires or (spec.requires == "material" and codes))}
    for key, tool in bind_tools(text, access, who).items():
        if key in BUILTINS or key not in LABELS:
            catalog[key] = tool.label
    from ..planning.routing import excluded_reads
    for key in excluded_reads(text):
        catalog.pop(key, None)
    return catalog


async def select_targets(text, targets, access, who, draft=None, *, blocked=()):
    """按目标顺序选键。同一单据能力只有在原文能够区分范围时才允许复用。"""
    from ..planning.contracts import plan_contract
    from ..planning.planner import infer
    from .search import search
    if not grounded_targets(text, targets, 1, investigate=bool(draft and draft.get("analysis"))):
        return None
    autonomous = bool(draft and draft.get("analysis"))
    discovered = (draft or {}).get("discovered")
    if draft and not draft.get("tasks"):
        draft = None
    labels = {key: label for key, label in available(text, access, who).items() if key not in blocked}
    if discovered is not None:
        # 绑定时再次求交，检索命中不能直接成为执行计划。
        labels = {key: labels[key] for key in discovered if key in labels}
    catalog = search(text, labels) if draft else search(text, labels, goals=targets)
    if not catalog:
        return None
    from pydantic import create_model
    from ...models.diagnosis import OrderKey
    schema = create_model("GoalPlan", __base__=plan_contract(catalog),
                          unfinished=(list[OrderKey], []))
    # 已有分类草案只做本地核验。旧模型或独立规划入口未提供时才需要模型选键。
    if draft:
        # 模型偶尔回显已展示的用途。只允许当前目录内唯一、完整的名称或说明，禁止模糊执行。
        descriptions = describe(catalog)
        def resolve(value):
            if value in catalog:
                return value
            matches = [key for key in catalog if value in (catalog[key], descriptions[key])]
            return matches[0] if len(matches) == 1 else value

        initial = schema.model_validate({**draft, "tasks": [resolve(k) for k in draft["tasks"]]})
        if len(initial.tasks) < len(targets) and len(set(initial.tasks)) == len(initial.tasks):
            return await select_targets(text, targets, access, who, blocked=blocked)
    proposal = initial if draft else await infer(access.planner, schema,
        f"只读能力目录 {describe(catalog)}。按给定目标顺序逐项选择最匹配的键，仅全仓与单物料单据可复用同一个键。"
        "未收完、没发走等未完成订单同时将对应键填入 unfinished，其他填空列表。没有适合的能力则不选，不猜测额外目标。需要分析时 analysis=true。",
        str(targets))
    if proposal and autonomous and len(targets) == 1 and len(proposal.tasks) > 1:
        # 同一原文目标可以并查同一物料的不同视图。禁止借此合并条件、时间或单据范围。
        from .descriptor import MATERIAL_VIEWS
        from ..planning.conditional import conditional
        from ..planning.routing import restrict_review
        if (not MATERIAL.search(targets[0]) or conditional(text)
                or len(set(proposal.tasks)) != len(proposal.tasks)
                or not set(proposal.tasks) <= MATERIAL_VIEWS.intersection(restrict_review(text, catalog))):
            return None
        targets = targets * len(proposal.tasks)
    if not proposal or len(proposal.tasks) != len(targets):
        return None
    if not set(proposal.unfinished) <= set(proposal.tasks):
        return None
    from ..planning.order_scope import bind_orders
    return bind_orders(text, targets, proposal, catalog)
