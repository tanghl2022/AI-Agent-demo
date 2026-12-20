from wms_agent.apps.skills import Catalog, Skill
from wms_agent.apps.warehouse.agent.planning.investigation_skills import discover_methods


def test_skill_hints_rank_only_existing_actions():
    entries = tuple(Skill(name=k, action=k, version=1, body="方法", description=d)
                    for k,d in [("stock","库存"), ("holds","占用来源"), ("locations","占用来源")])
    selected, choices = discover_methods({"stock":"库存","holds":"明细"}, "占用来源", Catalog(entries))
    assert list(selected) == list(choices) == ["holds","stock"]
    assert not discover_methods({"stock":"库存"}, "库存", Catalog(entries[1:]))[1]
