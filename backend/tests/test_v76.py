from types import SimpleNamespace
from unittest.mock import AsyncMock
from wms_agent.apps.warehouse.agent.capabilities.semantic import available, grounded_targets
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess


def test_catalog_bound_before_semantic_selection():
    access = ReadAccess(AsyncMock(), None, investigation=SimpleNamespace(), bindings={"bad": ("unknown", None)})
    text = "今天哪些货没发走，哪些还没收进来"
    who = {"warehouse": "W"}
    assert set(available(text, access, who)) == {"warehouse", "receipts", "shipments"}
    assert "locations" in available(text+" MAT001", access, who)
    assert not available(text+" MAT001 MAT002", access, who)
    assert not available(text, access, None)
    access.documents.assert_not_awaited()


def test_quotes_are_not_model_generated_queries():
    text = "今天哪些货没发走，哪些还没收进来"
    cues = ["没发走", "没收进来"]
    assert grounded_targets(text, cues, .95) == cues
    for bad in [cues[::-1], cues*2, ["没发走","发走"], ["没发走","库存"], ["没发走"]]:
        assert not grounded_targets(text, bad, .95)
    assert not grounded_targets(text, cues, .4)


async def test_semantic_selection():
    from wms_agent.apps.warehouse.agent.capabilities.semantic import select_targets
    text = "今天哪些货没发走，哪些还没收进来"
    targets = ["没发走", "没收进来"]
    model = AsyncMock()
    access = ReadAccess(AsyncMock(), None, planner=model)
    for keys in [["shipments"], ["shipments"]*2, ["shipments","bad"], ["shipments","receipts"]]:
        model.return_value = dict(tasks=keys, analysis=False)
        result = await select_targets(text, targets, access, {"warehouse":"W"})
        assert bool(result) == (keys == ["shipments","receipts"])
