"""Skill 只提供当前轮的调查方法，不能创造候选或传递工具内容。"""
import pytest
from wms_agent.apps.warehouse.agent.planning import investigation_skills as skills
from wms_agent.apps.warehouse.models.diagnosis import FollowUp


@pytest.mark.parametrize("key,phrase", [
    ("stock", "库存汇总"), ("holds", "预占明细"),
    (FollowUp.OPEN_INBOUND, "未完成入库"), (FollowUp.OPEN_OUTBOUND, "未完成出库"),
])
def test_single_skill(key, phrase):
    prompt = skills.prompt_for({key: "PRIVATE"})
    assert phrase in prompt and "PRIVATE" not in prompt
    assert prompt.count("## ") == 1


def test_isolation_and_composition():
    actions = {"stock": "", "holds": ""}
    assert skills.prompt_for(actions).count("## ") == 2
    assert skills.prompt_for(["holds"]).count("## ") == 1
    assert not skills.prompt_for(["../../.env"])
    assert not skills.prompt_for([])


def test_missing_method_stops(monkeypatch):
    def missing():
        raise FileNotFoundError("SKILL.md")
    monkeypatch.setattr(skills, "catalog", missing)
    assert not skills.prompt_for(["stock"])
