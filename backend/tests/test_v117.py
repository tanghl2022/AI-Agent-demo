from wms_agent.apps.warehouse.agent.capabilities.search import search
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS


def test_synonyms():
    assert next(iter(search("MAT001货位", LABELS))) == "locations"
    assert next(iter(search("占用", LABELS))) == "holds"
    assert search("货位", {"stock":"库存"}) == {"stock":"库存"}
    assert next(iter(search("货位", {"x":"单据", "y":"库位明细"}))) == "y"
