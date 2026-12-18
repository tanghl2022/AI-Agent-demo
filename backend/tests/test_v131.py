from wms_agent.apps.skills import Catalog, Skill
from wms_agent.apps.warehouse.agent.planning.investigation_skills import choices, decision_prompt


def test_semantic_method_choice():
    def skill(name, desc):
        return Skill(name=name, action="stock", description=desc, body=desc, version=1)
    library = Catalog((skill("freeze", "冻结"), skill("held", "预占")))
    options = choices(["stock"], "占用", library)
    assert list(options) == ["stock/held", "stock/freeze"]
    assert options["stock/held"].action == "stock"
    assert not choices(["holds"], "占用", library)
    assert "stock/held" in decision_prompt(options)


def test_selection_limited_to_eligible_methods():
    assert list(choices(["holds"], "库存冻结")) == ["holds"]
    assert not choices(["write"], "出库")
