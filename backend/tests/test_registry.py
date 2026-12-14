import asyncio
import pytest
from wms_agent.integrations.mcp.registry import Executor


async def test_limits():
    calls = []
    now = [1]
    gate = Executor("wms_query_stock", 1, clock=lambda: now[0])
    async def fail():
        calls.append(True)
        return {"error": "UPSTREAM_TIMEOUT"}

    with pytest.raises(KeyError):
        Executor("sql", 1)
    assert (await Executor("proposal_decide", 1).read(fail))["error"]["code"] == "FORBIDDEN"
    for _ in range(4):
        await gate.read(fail)
    assert len(calls) == 6
    now[0] += 16
    async def denied():
        calls.append(True)
        return {"error": "FORBIDDEN"}
    await gate.read(denied)
    assert len(calls) == 7 and not gate.failures


async def test_concurrency():
    busy = peak = 0
    gate = Executor("wms_query_locations", 1)
    async def call():
        nonlocal busy, peak
        busy += 1
        peak = max(peak, busy)
        await asyncio.sleep(.01)
        busy -= 1
        return {"success": True}
    await asyncio.gather(*(gate.read(call) for _ in range(25)))
    assert peak == gate.policy.concurrency
