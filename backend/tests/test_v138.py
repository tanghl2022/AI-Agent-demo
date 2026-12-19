import pytest
from wms_agent.apps.skills import discover
from wms_agent.apps.warehouse.agent.planning.investigation_skills import choices, decision_prompt


def library(tmp_path, extra):
    folder = tmp_path / "compare"
    folder.mkdir()
    (folder/"SKILL.md").write_text(f"""---
name: compare
description: 交叉核验
version: 1
action: stock
also_for: {extra}
---
复核同一时点证据
""",encoding="utf8")
    return discover(tmp_path, {"stock","holds"})


def test_multi_action_skills_never_grant_access(tmp_path):
    snapshot = library(tmp_path, "holds")
    selected = choices(["holds"], "占用", snapshot)
    assert list(selected) == ["holds"] and selected["holds"].actions == ("holds",)
    assert "stock" not in decision_prompt(selected)
    both = choices(["stock","holds"], "库存", snapshot)
    assert len(both) == 2 and decision_prompt(both).count("复核同一时点证据") == 1
    assert len(snapshot.methods(both)) == 1


@pytest.mark.parametrize("extra", ["stock", "write", "holds,holds", "holds,"])
def test_invalid_mapping(tmp_path, extra):
    with pytest.raises(ValueError):
        library(tmp_path, extra)
