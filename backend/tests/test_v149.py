from datetime import date, timedelta

import httpx
import pytest
from test_advice import agent
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.models.request_context import RequestContext


@pytest.mark.parametrize("mode,expected", [
    ("HEALTH_MISSING", "未查到今日或历史"),
    ("HEALTH_STALE", "最近历史批次日期"),
    ("HEALTH_HISTORY", "每日明细"),
    ("HEALTH_LOTS", "库存总账"),
    ("HEALTH_MANIFEST", "发布清单"),
    ("conflict", "缺失、过期或不一致"),
    ("future", "缺失、过期或不一致"),
])
async def test_snapshot_issue(mode, expected):
    async def read(tool, warehouse):
        day = date.today() - timedelta(days=1)
        if mode == "future":
            day = date.today() + timedelta(days=1)
        if mode == "conflict" and tool == "wms_shortage":
            day -= timedelta(days=1)
        return dict(success=False, error=mode if mode.startswith("HEALTH") else "HEALTH_STALE", lastDay=str(day))

    ctx = RequestContext(request_id="r", conversation_id="c", tenant_id="t", warehouse_id="WH001", user_id="u")
    result = await AgentService(None, read, ("t", "WH001")).chat("c", "库存健康", request_context=ctx)
    assert expected in result["answer"] and "health" not in result
    assert result["status"] == "FAILED"


async def test_advice_error_contract():
    async with agent(lambda req: httpx.Response(503, json=dict(
            error="HEALTH_STALE", lastDay="2025-01-01", detail="private"))) as client:
        for tool in ("wms_aging", "wms_shortage"):
            assert await client.advice_reader(tool, "WH001") == dict(
                success=False, error="HEALTH_STALE", lastDay="2025-01-01")
