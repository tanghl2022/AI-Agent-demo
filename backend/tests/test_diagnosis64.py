from datetime import date, datetime, timezone
from unittest.mock import AsyncMock

import pytest

from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.planning import Plan, Review
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.observability.context import current


def device_data():
    row = dict(type="CONVEYOR", id="CV01", state="ALARM", mode="AUTO", alarm="E301",
               task="SIM-PRIVATE", position="OUT-01", collectedAt=datetime.now(timezone.utc).isoformat())
    return dict(success=True, data=dict(warehouse="VCS-DEMO", simulation=True, devices=[row]))


@pytest.mark.parametrize("outbound,requested,expected", [(1,"open_outbound",1), (0,"open_outbound",0), (1,"none",0)])
async def test_evidence_gates_follow_up(chat, outbound, requested, expected):
    ask, agent, _ = chat
    async def docs(kind, filters):
        count = outbound if kind == "shipments" and "state" not in filters else 0
        rows = [dict(doc="PRIVATE", material="M", evidence="ok")] if count else []
        return dict(success=True, data=dict(warehouse="W", day=str(date.today()), rows=rows, total=count, summary=""))
    agent.documents.side_effect = docs
    agent.devices = AsyncMock(return_value=device_data())
    agent.planner = AsyncMock(side_effect=[Plan(tasks=["warehouse","devices"], analysis=True),
                                           Review(checks=["tasks"], follow_up=requested)])
    row = dict(input=0, output=0, calls=0, missing=0, tools=[])
    token = current.set(row)
    try:
        result = await ask("今天仓库运行情况如何？设备故障影响出库效率吗？")
    finally:
        current.reset(token)
    assert result["status"] == "PARTIAL" and "无法判断" in result["answer"]
    assert "演练出口" in result["answer"] and "PRIVATE" not in str(agent.planner.await_args)
    assert agent.planner.await_count == 2 and agent.devices.await_count == 1
    assert agent.documents.await_count == 7 + expected
    assert ("运营补查" in result["answer"]) == bool(expected)
    assert row["_steps"][-1] == dict(label="跨领域综合诊断",status="PARTIAL")
    if expected:
        assert agent.documents.await_args.args == ("shipments", {"from":str(date.today()),"to":str(date.today()),"state":"UNFINISHED"})
    if not outbound:
        assert "无法计算出库效率变化" in result["answer"]


@pytest.mark.parametrize("phrase,cues", [
    ("发货卡住了，会不会是机器在掉链子", ["发货卡住","机器"]),
    ("机台一直亮红灯，出货变慢跟它有关吗", ["出货变慢","机台一直亮红灯"]),
    ("分拣线亮红灯和装车排队有关系吗", ["装车排队","分拣线亮红灯"]),
])
async def test_semantic_route_without_replanning(chat, phrase, cues):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=.95, diagnosis_goal="alarms", diagnosis_cues=cues)
    agent.devices = AsyncMock(return_value=device_data())
    agent.planner = AsyncMock(return_value=Review(checks=["timeline"]))
    result = await ask(phrase)
    assert result["status"] == "PARTIAL" and "无法判断" in result["answer"]
    model.ainvoke.assert_awaited_once()
    agent.devices.assert_awaited_once_with("vcs_active_alarms", {})
    assert agent.planner.await_count == 1 and agent.planner.await_args.args[0] is Review


@pytest.mark.parametrize("text,confidence,cues", [
    ("发货卡住，是机器的问题吗", .3, ["发货卡住","机器"]),
    ("发货卡住，是机器的问题吗", .98, ["发货卡住","输送线"]),
    ("昨天发货卡住，是机器的问题吗", .98, ["发货卡住","机器"]),
    ("发货卡住，重启机器", .98, ["发货卡住","机器"]),
])
async def test_untrusted_semantic_plan_never_reads(chat, text, confidence, cues):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", confidence=confidence,
                                              diagnosis_goal="alarms", diagnosis_cues=cues)
    agent.devices = AsyncMock()
    result = await ask(text)
    assert result["status"] == "CLARIFICATION_REQUIRED"
    agent.devices.assert_not_awaited()
    agent.documents.assert_not_awaited()


async def test_old_alarm_cannot_trigger_device_risk():
    from wms_agent.apps.warehouse.subagents.device_analysis.agent import DeviceAnalysisSubAgent
    payload = device_data()
    payload["data"]["devices"][0]["collectedAt"] = "2020-01-01T00:00:00Z"
    result = await DeviceAnalysisSubAgent(AsyncMock(return_value=payload)).analyze("输送线故障")
    assert result["evidence"]["flags"] == ["unavailable"]
    assert "出口阻塞" not in result["answer"] and "SIM-PRIVATE" not in result["answer"]


async def test_follow_up_rejects_different_warehouse():
    from wms_agent.apps.warehouse.subagents.warehouse_operation.agent import WarehouseOperationSubAgent
    reader = AsyncMock(return_value=dict(success=True, data=dict(day=str(date.today()), warehouse="OTHER",
                       total=0, rows=[], summary="PRIVATE")))
    result = await WarehouseOperationSubAgent(reader, "W", ()).investigate("open_outbound")
    assert result["status"] == "FAILED" and "PRIVATE" not in result["answer"]
