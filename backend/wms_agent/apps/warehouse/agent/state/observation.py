"""本轮授权结果的最小投影，不保存业务原文或跨轮复用。"""
from dataclasses import dataclass
from ..capabilities.descriptor import PROVIDES


@dataclass(frozen=True)
class Observation:
    key: str
    status: str
    evidence: tuple[str, ...]

    @classmethod
    def from_result(cls, key, result):
        status = result["status"]
        facts = PROVIDES.get(key, (key,)) if status == "SUCCESS" else ()
        return cls(key, status, facts)
