"""请求级能力注册。仅将通过本地参数绑定的读取器交给规划器，图状态不保存客户端。"""
from dataclasses import dataclass
from functools import partial
from collections.abc import Callable
from ...models.records import RECORDS_BINDING, TOPICS
from ..inventory_records import answer_records
from ..order_inquiry import MATERIAL


@dataclass(frozen=True)
class BoundCapability:
    label: str
    invoke: Callable


def records(text, read, who):
    """仅绑定原文中的单个物料与单个记录主题，当前仓和会话来自可信上下文。"""
    codes = set(MATERIAL.findall(text))
    topics = [label for label in TOPICS if label in text]
    if not who or not who.get("_session") or len(codes) != 1 or len(topics) != 1:
        return None
    label = topics[0]
    query = f"{codes.pop()} {label}"
    return BoundCapability(label, partial(answer_records, query, read, who["warehouse"]))


BINDERS = {RECORDS_BINDING: records}


def bind_tools(text, access, who):
    """同一业务目标只绑定一个提供方，避免重名覆盖及重复读取。"""
    catalog = {}
    labels = set()
    for name, (kind, reader) in access.bindings.items():
        factory = BINDERS.get(kind)
        capability = factory(text, reader, who) if factory else None
        if capability and capability.label not in labels:
            catalog[name] = capability
            labels.add(capability.label)
    return catalog


def extend_choices(text, access, who, choices, notes):
    """仅在预先通过范围检查的复合任务上扩充候选，不允许覆盖内建键。"""
    from ..planning.contracts import LABELS
    tools = {k:v for k,v in bind_tools(text, access, who).items() if k not in LABELS}
    choices.extend(tools)
    if not tools and any(topic in text for topic in TOPICS):
        notes.append("未能绑定库存记录，请核对物料、授权会话和工具可用状态。")
    return tools
