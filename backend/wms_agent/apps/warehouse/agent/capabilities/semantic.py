"""让已有规划模型从本轮可用目录选择能力。模型不接收工具声明、凭证或参数。"""
from ..order_inquiry import MATERIAL
from ..devices import IDENTIFIER
from .catalog import bind_tools, describe, BUILTINS
from ...models.diagnosis import MIN_DIAGNOSIS_CONFIDENCE, MAX_CUE_LENGTH
from wms_agent.config import PLANNING


def grounded_targets(text, targets, confidence):
    """目标必须来自不同原文位置，不能用重复或模型改写的句子扩展查询。"""
    if confidence < MIN_DIAGNOSIS_CONFIDENCE or not 2 <= len(targets) <= PLANNING.max_tasks:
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
    if not who or not who.get("warehouse") or len(codes) > 1 or IDENTIFIER.search(text):
        return {}
    from .descriptor import DIRECTORY
    catalog = {key: spec.label for key,spec in DIRECTORY.items()
               if key not in BUILTINS and getattr(access,spec.provider,None)
               and (not spec.requires or (spec.requires == "material" and codes))}
    for key, tool in bind_tools(text, access, who).items():
        if key in BUILTINS or key not in LABELS:
            catalog[key] = tool.label
    return catalog


async def select_targets(text, targets, access, who, draft=None):
    """一次结构化调用按目标顺序选键，未覆盖、越界和重复能力均退回澄清。"""
    from ..planning.contracts import plan_contract
    from ..planning.planner import infer
    from .search import search
    if not grounded_targets(text, targets, 1):
        return None
    labels = available(text, access, who)
    catalog = search(text, labels) if draft else search(text, labels, goals=targets)
    if len(catalog) < len(targets):
        return None
    from pydantic import create_model
    from typing import Literal
    schema = create_model("GoalPlan", __base__=plan_contract(catalog),
                          unfinished=(list[Literal["receipts", "shipments"]], []))
    # 已有分类草案只做本地核验。旧模型或独立规划入口未提供时才需要模型选键。
    if draft:
        initial = schema.model_validate(draft)
        if len(initial.tasks) < len(targets) and len(set(initial.tasks)) == len(initial.tasks):
            return await select_targets(text, targets, access, who)
    proposal = initial if draft else await infer(access.planner, schema,
        f"只读能力目录 {describe(catalog)}。按给定目标顺序逐项选择一个最匹配的键，tasks 不可重复。"
        "未收完、没发走等未完成订单同时将对应键填入 unfinished，其他填空列表。没有适合的能力则不选，不猜测额外目标。需要分析时 analysis=true。",
        str(targets))
    if not proposal or len(proposal.tasks) != len(targets) or len(set(proposal.tasks)) != len(targets):
        return None
    if not set(proposal.unfinished) <= set(proposal.tasks):
        return None
    return proposal, {key: catalog[key] for key in proposal.tasks}
