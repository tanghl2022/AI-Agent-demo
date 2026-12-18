"""二次发现只检索可用能力，模型给出的检索词不参与参数绑定。"""
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.capabilities.search import discover, preview
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS, Plan
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult


def test_directory_and_matching():
    labels = {k:LABELS[k] for k in ("warehouse","receipts","shipments","holds","stock","locations")}
    first = preview("货架", labels)
    assert "演练" not in first and "知识" not in first
    assert set(discover(["库存库位"], labels)) == {"stock", "locations"}
    assert "shipments" in discover(["shipments"], labels)
    assert "holds" in discover(["预占"], labels)
    assert discover(["zznomatch"], labels) == []
    assert discover(["知识检索"], {}) == []


@pytest.mark.parametrize("query,success", [("预占明细", True), ("nonsense", False)])
async def test_refine_before_read(chat, query, success):
    ask, agent, model = chat
    agent.investigation = N(stock=AsyncMock())
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=1, investigate=True,
        targets=["MAT001 都让谁给留了"], tool_queries=[query])
    agent.planner = AsyncMock(return_value=Plan(tasks=["holds"],analysis=False))
    result = await ask("今天看看 MAT001 都让谁给留了，如果发现异常就继续查")
    assert agent.documents.await_count == int(success)
    if success:
        assert agent.documents.await_args.args[1]["material"] == "MAT001"
        agent.planner.assert_awaited_once()
    else:
        assert result["status"] == "CLARIFICATION_REQUIRED"
        agent.planner.assert_not_awaited()


async def test_query_cannot_change_entity_or_become_tool_input(chat):
    ask, agent, model = chat
    agent.investigation = N(stock=AsyncMock(return_value="当前物料库存"))
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=1, investigate=True,
        targets=["MAT001 还剩几件"], tool_queries=["库存 MAT999"])
    agent.planner = AsyncMock(return_value=Plan(tasks=["stock"],analysis=False))
    await ask("今天看看 MAT001 还剩几件，如果异常就继续调查")
    agent.investigation.stock.assert_awaited_once_with("MAT001")
    assert "MAT999" not in str(agent.planner.await_args_list)
    agent.documents.assert_not_awaited()
