"""只恢复白名单内的物料追问。补码仅可消费一次，所有读取仍走正常请求链。"""
import re
from ..inventory_records import TOPICS
from ..order_inquiry import MATERIAL

VIEWS = {"放哪儿":"库位", "放在哪":"库位", "库位":"库位", "还剩多少":"库存",
         "库存":"库存", "还能用多少":"可用库存", **{key:key for key in TOPICS}}
PENDING = "await_material:"
REFERENCE = re.compile(r"(?:那|再查)?(?:它|这个物料|这款物料)的?(.+?)(?:呢)?[？?。]?")


def resolve(message, memory, key):
    """只接受独立代词问句和整句物料编码，不把任意旧文本拼入提示词。"""
    focus = memory.get(key)
    text = message.strip()
    if focus and focus.topic.startswith(PENDING):
        memory.forget(key)
        view = focus.topic.removeprefix(PENDING)
        if MATERIAL.fullmatch(text) and view in VIEWS.values():
            return f"查 {text} {view}", None
    match = REFERENCE.fullmatch(text)
    view = VIEWS.get(match[1]) if match else None
    if not view:
        return message, None
    if focus and focus.material:
        return f"查 {focus.material} {view}", None
    memory.remember(key, "", PENDING + view)
    return message, dict(intent="INVENTORY_RECORDS" if view in TOPICS else "UNKNOWN",
                         status="CLARIFICATION_REQUIRED", answer=f"要查询哪个物料的{view}？请指定物料编码。")
