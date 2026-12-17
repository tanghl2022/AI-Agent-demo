from unittest.mock import AsyncMock
from warehouse_chat import chat
from wms_agent.config import MemoryLimits
from wms_agent.security.context import principal
from wms_agent.apps.warehouse.agent.state.focus import FocusMemory


def test_expiry_and_eviction():
    time=[0]
    memory=FocusMemory(MemoryLimits(1,10),lambda:time[0])
    memory.remember("a","M1","inventory")
    memory.remember("b","M2","inventory")
    assert not memory.get("a") and memory.get("b").material=="M2"
    time[0]=10
    assert not memory.get("b")


async def test_followup_reloads_records(chat):
    ask, agent, _=chat
    principal.get()["_session"]="isolated"
    async def read(kind,material,page):
        return dict(success=True,data=dict(kind=kind,material=material,page=page,warehouse="W",rows=[],more=False))
    agent.records=AsyncMock(side_effect=read)
    await ask("查 MAT001 库存流水")
    assert (await ask("它的批次库存呢？"))["status"]=="SUCCESS"
    agent.records.assert_awaited_with("lotstock","MAT001",1)
    assert (await ask("它的批次库存呢？","other"))["status"]=="CLARIFICATION_REQUIRED"
    await ask("查 MAT002 库存流水")
    await ask("它的批次库存呢？")
    agent.records.assert_awaited_with("lotstock","MAT002",1)
