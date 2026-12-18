from types import SimpleNamespace as N
from unittest.mock import AsyncMock
from wms_agent.apps.warehouse.agent.capabilities.semantic import select_targets
from wms_agent.apps.warehouse.agent.planning.contracts import Plan


async def test_incomplete_draft_replanned_by_original_goals():
    reader = AsyncMock(return_value=Plan(tasks=["stock", "locations", "holds"], analysis=True))
    access = N(investigation=True, documents=True, planner=reader, bindings={})
    targets = ["多少能用", "放在哪儿", "被谁占着"]
    text = "MAT001 " + "，".join(targets)
    result = await select_targets(text, targets, access, {"warehouse":"W"},
                                  dict(tasks=["stock"], analysis=False))
    assert result[0].tasks == ["stock", "locations", "holds"]
    assert await select_targets(text, ["编造", "被谁占着"], access, {"warehouse":"W"}) is None
    reader.assert_awaited_once()
