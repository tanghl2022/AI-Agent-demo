"""业务方法目录与仓库授权边界。"""
import pytest
from wms_agent.apps.skills import discover
from wms_agent.apps.warehouse.agent.planning import investigation_skills as planning


def write(root, name="sample", action="stock", body="调查", extra=""):
    folder = root / name
    folder.mkdir()
    path = folder / "SKILL.md"
    path.write_text(f"---\nname: {name}\ndescription: 示例\nversion: 1\naction: {action}\n{extra}---\n{body}", encoding="utf8")
    return path


def test_discovery_and_selection(tmp_path):
    write(tmp_path, "second", body="乙")
    write(tmp_path, "first", body="甲")
    write(tmp_path, "other", "holds", "PRIVATE")
    catalog = discover(tmp_path, {"stock", "holds"})
    assert catalog.methods(["stock", "stock"]) == ("甲", "乙")
    assert catalog.methods(["holds"]) == ("PRIVATE",)
    assert not catalog.methods(["stock", "unregistered"])
    assert not catalog.methods([])
    assert catalog.entries[0].name == "first"
    assert catalog.entries[0].version == 1


@pytest.mark.parametrize("kwargs", [
    {"action": "write"}, {"body": " "}, {"extra": "action: stock\n"},
    {"extra": "script: anything\n"}, {"extra": "other: !!python/object:whatever {}\n"},
    {"name": "Bad Name"}, {"action": "!!custom stock"},
])
def test_invalid_metadata(tmp_path, kwargs):
    write(tmp_path, **kwargs)
    with pytest.raises(ValueError):
        discover(tmp_path, {"stock"})


@pytest.mark.parametrize("content", ["invalid", "---\nname: a\n---\nbody", "---\n[broken\n---\nbody"])
def test_malformed_file(tmp_path, content):
    write(tmp_path).write_text(content, encoding="utf8")
    with pytest.raises(ValueError):
        discover(tmp_path, {"stock"})


def test_directory_must_match_name(tmp_path):
    path = write(tmp_path)
    path.parent.rename(tmp_path / "different")
    with pytest.raises(ValueError):
        discover(tmp_path, {"stock"})


def test_real_catalog_and_missing_action(tmp_path):
    assert {entry.action for entry in planning.catalog().entries} == planning.ACTIONS
    write(tmp_path)
    assert not discover(tmp_path, planning.ACTIONS).methods(["holds"])

def test_missing_file(tmp_path):
    (tmp_path / "unpublished").mkdir()
    with pytest.raises(ValueError):
        discover(tmp_path, {"stock"})


def test_broken_catalog_stops_review(monkeypatch):
    def broken():
        raise ValueError("invalid")
    monkeypatch.setattr(planning, "catalog", broken)
    assert planning.prompt_for(["stock"]) == ""
