"""全仓调查依赖实际授权信号，不能把历史缺货当成今日事实。"""
from datetime import date
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.apps.warehouse.agent.planning.contracts import Plan
from wms_agent.apps.warehouse.models.diagnosis import FollowUp


@pytest.mark.parametrize("case", ["today","stop","historical","failed","forged","negated","both","extra","echo","daily"])
async def test_adaptive_warehouse_review(chat, case):
    ask, agent, model = chat
    text = "今天仓库整体运行情况怎么样，如果发现异常就自行追查原因"
    if case == "negated":
        text += "，不要查出库订单"
    from wms_agent.apps.warehouse.agent.capabilities.descriptor import DIRECTORY
    goals = ["今天仓库整体运行情况"]
    if case == "extra":
        goals.append("如果发现异常就自行追查原因")
    model.ainvoke.return_value = IntentResult(intent="DAILY_OVERVIEW" if case=="daily" else "COMPOUND_READ",
        confidence=1,investigate=True,
        targets=goals,capabilities=[DIRECTORY["warehouse"].description if case == "echo" else "warehouse"])
    action = {"stop":"stop", "forged":"stock"}.get(case,FollowUp.OPEN_OUTBOUND.value)
    agent.planner = AsyncMock(side_effect=[Plan(tasks=[action],analysis=False),
                                          Plan(tasks=[FollowUp.OPEN_INBOUND.value],analysis=False)])
    reads = []

    async def read(kind, filters):
        if case == "failed" and kind == "counts":
            return dict(success=False,status=403)
        if filters.get("from") and filters.get("state") == "UNFINISHED":
            reads.append(kind)
        present = (kind == "shipments" and (case != "historical" or not filters.get("from"))
                   or case == "both" and kind == "receipts")
        state = "SHORT" if filters.get("state") == "SHORT" else "OPEN"
        rows = [dict(doc="PRIVATE", material="MAT900", lot="", state=state,
                     planned=1, actual=0, evidence="PRIVATE")] if present else []
        return dict(success=True,data=dict(warehouse="W",day=str(date.today()),total=len(rows),rows=rows,summary=""))

    agent.documents.side_effect = read
    result = await ask(text)
    assert reads == {"today":["shipments"], "both":["shipments","receipts"],
                     "extra":["shipments"], "echo":["shipments"], "daily":["shipments"]}.get(case, [])
    assert "PRIVATE" not in str(agent.planner.await_args_list)
    if reads:
        assert "运营补查" in result["answer"] and "不能确认具体订单" not in result["answer"]
        assert "今日缺货" in str(agent.planner.await_args_list[0])


def test_dynamic_binding_cannot_impersonate_follow_up():
    from types import SimpleNamespace
    from wms_agent.apps.warehouse.agent.capabilities.catalog import bind_tools
    from wms_agent.apps.warehouse.models.records import RECORDS_BINDING
    access = SimpleNamespace(bindings={FollowUp.OPEN_OUTBOUND.value: (RECORDS_BINDING, AsyncMock())})
    assert not bind_tools("MAT900 库存流水", access, {"warehouse":"W", "_session":"test"})
