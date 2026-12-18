"""复合调查的模型语义、单据范围和受控补查。"""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.apps.warehouse.agent.planning.contracts import Plan

QUESTION = "帮我分析一下今天仓库的出入库情况，看看有哪些货还没收完，哪些订单还没发走。另外，重点帮我调查一下 MAT001 为什么会出现缺货，明明仓库里还有货，为什么不能正常发货？请根据实际查询结果自主调查，如果发现异常就进一步追查，最后告诉我可能的原因、判断依据以及改善建议。没有充分证据的地方请明确说明。"


@pytest.mark.parametrize("case", ["short", "empty", "denied", "stock_first"])
async def test_investigation_scope(chat, case):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=1, investigate=True,
        targets=["今天仓库的出入库情况","哪些货还没收完","哪些订单还没发走","MAT001 为什么会出现缺货"],
        capabilities=["warehouse","receipts","shipments","stock" if case=="stock_first" else "shipments"],
        unfinished=["receipts","shipments"])
    agent.investigation = SimpleNamespace(stock=AsyncMock(return_value="已查库存"))
    agent.planner = AsyncMock(return_value=Plan(tasks=["stock"],analysis=False))
    calls = []

    async def read(kind, filters):
        calls.append((kind,filters))
        if filters.get("material") and case == "denied":
            return dict(success=False,status=403)
        row = dict(material="MAT001",state="SHORT",doc="PRIVATE",planned=5,actual=0,lot="",evidence="")
        rows = [row] if filters.get("material") and case in {"short", "stock_first"} else []
        return dict(success=True,data=dict(warehouse="W",day=date.today().isoformat(),
                                           rows=rows,total=len(rows),summary="核对完成"))
    agent.documents.side_effect = read
    result = await ask(QUESTION)
    assert result["status"] == ("SUCCESS" if case in {"short","stock_first"} else "PARTIAL"), result["answer"]
    model.ainvoke.assert_awaited_once()
    for kind in ("receipts", "shipments"):
        assert any(key == kind and not f.get("material") and f.get("state") == "UNFINISHED"
                   for key,f in calls)
    assert [(k,f.get("state")) for k,f in calls if f.get("material") == "MAT001"] == [("shipments","SHORT")]
    assert agent.investigation.stock.await_count == int(case in {"short","stock_first"})
    assert "PRIVATE" not in str(agent.planner.await_args_list)
    assert "建议" in result["answer"]
    if case in {"empty","denied"}:
        assert "不能确认" in result["answer"] and "已查库存" not in result["answer"]


@pytest.mark.parametrize("investigate", [True, False])
async def test_no_read_before_unsupported_condition(chat, investigate):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=1,
        investigate=investigate, targets=["今天仓库运行情况","查出库订单"],
        capabilities=["warehouse","shipments"])
    result = await ask("今天仓库运行情况，如果配送中心停工就查出库订单")
    agent.documents.assert_not_awaited()
    assert result["status"] == "CLARIFICATION_REQUIRED"


async def test_one_goal_with_open_ended_instruction(chat):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=1, investigate=True,
        targets=["MAT001 的出库订单为什么缺货"], capabilities=["shipments"], unfinished=["shipments"])
    await ask("今天 MAT001 的出库订单为什么缺货，如果有问题就自己顺着线索查")
    agent.documents.assert_awaited_once()
    assert agent.documents.await_args.args[1]["material"] == "MAT001"
    assert agent.documents.await_args.args[1]["state"] == "SHORT"


def test_unfinished_schema_uses_only_order_keys():
    from wms_agent.apps.warehouse.models.diagnosis import ORDER_NAMES
    schema = IntentResult.model_json_schema()["properties"]["unfinished"]["items"]
    assert set(schema["enum"]) == set(ORDER_NAMES)
