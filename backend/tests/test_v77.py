from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult


@pytest.mark.parametrize("bad", ["", "missing", "range", "invalid", "wrong_filter"])
async def test_spoken_goals_through_chat(chat, bad):
    ask, agent, model = chat
    cues = ["没发走", "没收进来", "还能用多少"]
    text = "今天哪些货没发走，哪些还没收进来，MAT001 还能用多少？"
    if bad == "range":
        text = "昨天" + text
    if bad == "invalid":
        cues[0] = "发货异常"
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=.96, targets=cues)
    agent.investigation = SimpleNamespace(run=AsyncMock(return_value=None), stock=AsyncMock(return_value="库存结果"))
    orders = ["shipments", "receipts"]
    agent.planner = AsyncMock(return_value=dict(tasks=orders if bad=="missing" else orders+["stock"],
                                unfinished=["stock"] if bad=="wrong_filter" else orders, analysis=False))
    reply = await ask(text)
    if bad:
        assert reply["status"] == "CLARIFICATION_REQUIRED"
        agent.documents.assert_not_awaited()
        agent.investigation.stock.assert_not_awaited()
    else:
        assert reply["status"] == "SUCCESS" and "库存结果" in reply["answer"]
        assert {call.args[0] for call in agent.documents.await_args_list} == set(orders)
        assert all(call.args[1]["state"] == "UNFINISHED" for call in agent.documents.await_args_list)
        assert all("material" not in call.args[1] for call in agent.documents.await_args_list)
        agent.investigation.stock.assert_awaited_once_with("MAT001")
