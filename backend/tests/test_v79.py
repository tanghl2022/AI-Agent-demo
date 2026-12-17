from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.state.focus import FocusMemory
from wms_agent.apps.warehouse.agent.state.reference import resolve
from wms_agent.security.context import principal
from unittest.mock import AsyncMock


def test_switch_cancel_and_scoped_references():
    memory = FocusMemory()
    for code in ["MAT001", "MAT002"]:
        memory.remember("a", code, "inventory")
        assert resolve("它放哪儿？", memory, "a")[0] == f"查 {code} 库位"
        assert resolve("那它还剩多少呢？", memory, "a")[0] == f"查 {code} 库存"
    assert resolve("它放哪儿？", memory, "b")[1]
    resolve("取消", memory, "b")
    assert resolve("MAT001", memory, "b") == ("MAT001", None)
    assert resolve("它还剩多少？", memory, "b")[1]
    assert resolve("MAT002", memory, "b")[0] == "查 MAT002 库存"
    assert resolve("MAT003", memory, "b")[0] == "MAT003"


async def test_clarify_then_query_in_chat(chat):
    ask, agent, model = chat
    principal.get()["_session"] = "isolated"
    agent.records = AsyncMock(return_value=dict(success=True, data=dict(warehouse="W",kind="movements",
                                         material="MAT002",page=1,rows=[],more=False)))
    assert (await ask("它的库存流水呢？"))["status"]=="CLARIFICATION_REQUIRED"
    agent.records.assert_not_awaited()
    assert (await ask("MAT002"))["status"]=="SUCCESS"
    agent.records.assert_awaited_once_with("movements","MAT002",1)
    model.ainvoke.assert_not_awaited()
