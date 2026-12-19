"""从原文构建单据读取实例。模型只选择基础能力，实例键仅由本地生成。"""
import re
from ...models.diagnosis import ORDER_NAMES
from ..order_inquiry import MATERIAL


MATERIAL_ORDERS = {key: f"{key}:material" for key in ORDER_NAMES}


def clause(text, cue):
    """按原文位置找所属子句，防止相邻目标的物料、状态相互覆盖。"""
    parts = re.split(r"[，,。；;？?]|顺便|同时|另外", text)
    return next((part for part in parts if cue in part), cue)


def _label_scopes(labels, key):
    """摘要只标注范围类别，不在工具名称里携带用户或物料标识。"""
    labels[MATERIAL_ORDERS[key]] = labels[key] + "（指定物料）"
    labels[key] += "（全仓）"


def bind_orders(text, targets, proposal, catalog):
    """同一收发能力可用于两个独立范围。歧义和相同范围的重复请求拒绝执行。"""
    keys = proposal.tasks.copy()
    labels = {key: catalog[key] for key in keys}
    repeated = {key for key in keys if keys.count(key) > 1}
    for key in repeated:
        if key not in ORDER_NAMES or keys.count(key) != 2:
            return None
        indices = [i for i, task in enumerate(keys) if task == key]
        parts = [clause(text, targets[i]) for i in indices]
        if any("该物料" in part or "它的" in part for part in parts):
            return None
        bound = [i for i, part in zip(indices, parts) if MATERIAL.search(part)]
        if len(bound) != 1 or len(set(MATERIAL.findall(text))) != 1:
            return None
        instance = MATERIAL_ORDERS[key]
        keys[bound[0]] = instance
        _label_scopes(labels, key)
    return proposal.model_copy(update={"tasks": keys}), labels


def complete_order_evidence(text, tasks, scopes, labels):
    """库存快照无法证明点名物料是否缺货。复用已选的全仓出库能力核验该独立目标。"""
    from .fusion import SHORTAGE
    from .routing import TODAY, restrict_review
    from wms_agent.config import PLANNING
    key = "shipments"
    instance = MATERIAL_ORDERS[key]
    if (key not in scopes or instance in tasks or not TODAY.search(text)
            or MATERIAL.search(clause(text, scopes[key])) or not restrict_review(text, {key: labels[key]})):
        return
    for task, cue in tuple(scopes.items()):
        part = clause(text, cue)
        if task not in {"stock", "holds"} or not MATERIAL.search(part) or not SHORTAGE.search(part):
            continue
        if len(tasks) >= PLANNING.max_tasks:
            return
        tasks.append(instance)
        scopes[instance] = cue
        _label_scopes(labels, key)
        return
