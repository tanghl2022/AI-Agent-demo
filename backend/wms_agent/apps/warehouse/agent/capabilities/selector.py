"""只从原文确认物料维度。多个目标交给 Planner，保持单项快速路径。"""
from ..order_inquiry import MATERIAL
from ...models.records import TOPICS

FACETS = {
    "locations": ("库位", "存放在哪", "放在哪", "放哪里", "存放位置", "放哪儿"),
    "stock": ("库存", "还剩多少", "剩余数量", "剩多少", "还有多少"),
    "holds": ("预占",),
}


def material_goals(text):
    if len(set(MATERIAL.findall(text))) != 1:
        return (), ()
    records = tuple(topic for topic in TOPICS if topic in text)
    for topic in records:
        text = text.replace(topic, "")
    keys = tuple(key for key, terms in FACETS.items() if any(term in text for term in terms))
    return keys, records


def multi_material_goal(text):
    keys, records = material_goals(text)
    return bool(("locations" in keys and ("stock" in keys or records)) or ("stock" in keys and records))
