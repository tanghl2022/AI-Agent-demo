"""本轮授权结果的最小投影，不保存业务原文或跨轮复用。"""
from dataclasses import dataclass
from ..capabilities.descriptor import PROVIDES


@dataclass(frozen=True)
class Observation:
    key: str
    status: str
    evidence: tuple[str, ...]

    matched: bool | None = None
    truncated: bool = False
    states: tuple[str, ...] = ()

    def summary(self):
        """供复核模型使用的有限投影，不包含原始工具文本、用户标识或订单行。"""
        data = {"status": self.status}
        if self.matched is not None:
            data.update(matched=self.matched,truncated=self.truncated,states=list(self.states))
        return data

    @classmethod
    def from_result(cls, key, result):
        status = result["status"]
        facts = PROVIDES.get(key, (key,)) if status == "SUCCESS" else ()
        scope = result.get("policy_scope") or {}
        if status != "SUCCESS" or type(scope.get("matched")) is not bool:
            return cls(key,status,facts)
        from ..documents import STATES
        states = tuple(s for s in scope.get("states",()) if s in STATES.values())
        return cls(key,status,facts,scope["matched"],scope.get("truncated") is True,states)
