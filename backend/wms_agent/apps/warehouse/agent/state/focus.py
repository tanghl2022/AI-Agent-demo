"""会话摘要仅保存物料与主题。实时数量、单据和身份凭证不进入摘要。"""
from collections import OrderedDict
from dataclasses import dataclass
from time import monotonic
from wms_agent.config import MEMORY


@dataclass(frozen=True)
class Focus:
    material: str
    topic: str
    expires: float


class FocusMemory:
    def __init__(self, limits=MEMORY, clock=monotonic):
        self.items = OrderedDict()
        self.clock, self.limits = clock, limits

    def remember(self, key, material, topic):
        self.items[key] = Focus(material, topic, self.clock()+self.limits.ttl_seconds)
        self.items.move_to_end(key)
        if len(self.items) > self.limits.capacity:
            self.items.popitem(last=False)

    def get(self, key):
        now = self.clock()
        while self.items and next(iter(self.items.values())).expires <= now:
            self.items.popitem(last=False)
        return self.items.get(key)

    def forget(self, key):
        self.items.pop(key, None)
