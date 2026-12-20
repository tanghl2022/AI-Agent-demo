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
    material_bound: bool = False
    active_hold: bool | None = None
    frozen: bool | None = None

    @property
    def triggers(self):
        """只在本地把已核实的业务状态映射到可调查信号。"""
        from ..documents import STATES
        if not self.complete:
            return frozenset()
        codes = {code for code, value in STATES.items() if self.material_bound and value in self.states}
        if self.active_hold:
            codes.add("HELD")
        return frozenset(codes)

    @property
    def complete(self):
        """读取成功仍可能只有部分记录或没有匹配事实。"""
        return bool(self.evidence) and not self.truncated and self.matched is not False

    def confirms(self, field, value):
        """未结清单空匹配只能证明该查询内没有未结记录。"""
        if type(value) is not bool:
            return False
        if field == "backlog" and self.matched is False:
            return self.status == "SUCCESS" and not self.truncated and value is False
        return self.complete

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
        if status != "SUCCESS":
            return cls(key,status,facts)
        active = result.get("active_hold")
        local = dict(material_bound=result.get("material_bound") is True,
                     frozen=result.get("frozen") if type(result.get("frozen")) is bool else None,
                     active_hold=active if type(active) is bool else None)
        if type(scope.get("matched")) is not bool:
            return cls(key, status, facts, **local)
        from ..documents import STATES
        states = tuple(s for s in scope.get("states",()) if s in STATES.values())
        return cls(key,status,facts,scope["matched"],scope.get("truncated") is True,states, **local)


def observations(results):
    """按调用键建立本轮只读视图，保留失败项，供去重、覆盖和核验共用。"""
    return {key: Observation.from_result(key, result) for key, result in results.items()}
