from datetime import date
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult


@pytest.mark.parametrize("mode", ["read", "empty", "denied", "stop", "unknown"])
async def test_evidence_branch(chat, mode):
    ask, agent, model = chat
    question = "今天仓库运行怎么样，如果有今日缺货，再查未完成的出库订单"
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=.96,
                                               targets=["今天仓库运行怎么样","未完成的出库订单"])
    async def read(kind, filters):
        if mode=="denied" and kind=="counts":
            return dict(success=False, status=403)
        present = mode!="empty" and filters.get("state")=="SHORT"
        rows = [dict(doc="PRIVATE", material="M", evidence="PRIVATE", planned=1, actual=0, state="OPEN")] if present else []
        return dict(success=True, data=dict(warehouse="W", day=str(date.today()), rows=rows, total=len(rows), summary=""))
    agent.documents.side_effect = read
    key = dict(stop="stop", unknown="unregistered").get(mode, "shipments")
    agent.planner = AsyncMock(side_effect=[dict(tasks=["warehouse","shipments"], unfinished=["shipments"],
                                                analysis=False), dict(tasks=[key],analysis=False)])
    reply = await ask(question)
    assert agent.documents.await_count == (8 if mode=="read" else 7)
    assert ("未补查" in reply["answer"]) == (mode!="read")
    assert agent.planner.await_count == (1 if mode in {"empty","denied"} else 2)
    assert "PRIVATE" not in str(agent.planner.await_args_list)
