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


@dataclass(frozen=True)
class CapabilityDefinition:
    """跨请求只保存模型可见的用途和绑定工厂，不保存身份或检索结果。"""
    label: str
    description: str
    bind: Callable


from .descriptor import DIRECTORY, KNOWLEDGE
KNOWLEDGE_LABEL = DIRECTORY[KNOWLEDGE].label
KNOWLEDGE_DESCRIPTION = DIRECTORY[KNOWLEDGE].description


def knowledge(text, access, who):
    """检索问题只取自本轮用户输入，不接受模型提供的身份、工具地址或知识库范围。"""
    rag = getattr(access, "rag", None)
    if not rag or not who or not who.get("warehouse") or not text.strip():
        return None
    from ..planning.fusion import retrieve
    return BoundCapability(KNOWLEDGE_LABEL, partial(retrieve, rag, text.strip()))


BUILTINS = {KNOWLEDGE: CapabilityDefinition(KNOWLEDGE_LABEL, KNOWLEDGE_DESCRIPTION, knowledge)}


def describe(labels):
    """能力描述只用于模型选键，显示名称与工具参数分离。"""
    return {key: DIRECTORY[key].description if key in DIRECTORY else label for key,label in labels.items()}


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
    from ...models.diagnosis import FOLLOW_UP_READS
    from ..planning.order_scope import MATERIAL_ORDERS
    catalog = {key: item for key, spec in BUILTINS.items() if (item := spec.bind(text, access, who))}
    labels = {item.label for item in catalog.values()}
    for name, (kind, reader) in access.bindings.items():
        if name in BUILTINS or name in FOLLOW_UP_READS or name in MATERIAL_ORDERS.values() or name == "stop":
            continue
        factory = BINDERS.get(kind)
        capability = factory(text, reader, who) if factory else None
        if capability and capability.label not in labels:
            catalog[name] = capability
            labels.add(capability.label)
    return catalog


def extend_choices(text, access, who, choices, notes):
    """仅在预先通过范围检查的复合任务上扩充候选，不允许覆盖内建键。"""
    from ..planning.contracts import LABELS
    bound = bind_tools(text, access, who)
    choices.extend(key for key in BUILTINS if key in bound and key not in choices)
    tools = {k:v for k,v in bound.items() if k not in LABELS}
    choices.extend(tools)
    if not tools and any(topic in text for topic in TOPICS):
        notes.append("未能绑定库存记录，请核对物料、授权会话和工具可用状态。")
    return tools
