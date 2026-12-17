"""V65 将范围、模型建议和工具证据分开验证，避免用回答文本代替调用断言。"""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.nodes.agent.context_merge import merge_agent_context
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import (
    create_intent_recognition_node, rule_intent,
)
from wms_agent.apps.warehouse.agent.planning import Plan, Review
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.observability.context import current


@pytest.mark.parametrize("text,cues", [
    ("今天仓库整体运行怎么样？装车排队会不会和机器亮红灯有关？", ["装车排队","机器亮红灯"]),
    ("输送线亮红灯，装车排队跟它有关吗？", ["装车排队","输送线亮红灯"]),
])
async def test_single_domain_hit_does_not_swallow_second_goal(chat, text, cues):
    ask, agent, model = chat
    assert rule_intent(text) is None
    model.ainvoke.return_value = IntentResult(intent="COMPOUND_READ", diagnosis_goal="alarms",
                                              confidence=.95, diagnosis_cues=cues)
    agent.devices = AsyncMock(return_value={"success":False})
    agent.planner = AsyncMock(return_value=Review(checks=["tasks"]))
    result = await ask(text)
    assert result["status"] == "PARTIAL" and "仓库运行概览" in result["answer"]
    assert agent.documents.await_count == 7 and agent.devices.await_count == 1
    assert model.ainvoke.await_count == 1 and agent.planner.await_count == 1
    assert agent.planner.await_args.args[0] is Review


async def test_neighbour_and_entity_switch(chat):
    ask, agent, model = chat
    await ask("今天仓库整体运行怎么样？")
    assert agent.documents.await_count == 7
    node = create_intent_recognition_node(SimpleNamespace(with_structured_output=lambda *a, **k: model))
    state = {}
    for text, code in [("查 MAT001 库存","MAT001"), ("改查 MAT002 库存","MAT002"), ("取消",None)]:
        state["user_message"] = text
        state.update(await node(state))
        state.update(merge_agent_context(state))
        assert state["material_code"] == code and not state["turn_diagnosis_goal"]
    assert state["intent"] == "CANCEL"
    model.ainvoke.assert_not_awaited()


@pytest.mark.parametrize("action,mode,expected", [
    ("open_inbound","full","receipts"),
    ("open_outbound","full","shipments"),
    ("none","full",None),
    ("open_inbound","no_receipts",None),
    ("open_inbound","denied",None),
    ("open_inbound","already_read",None),
    ("open_inbound","unknown_usage",None),
    ("open_inbound","failed_follow_up","receipts"),
    ("unregistered","full",None),
])
async def test_same_question_different_evidence(chat, action, mode, expected):
    ask, agent, _ = chat
    question = "今天仓库运行怎么样？设备故障影响入库和出库效率吗？"
    tasks = ["warehouse","alarms"]
    if mode == "already_read":
        question += "另列入库订单"
        tasks.append("receipts")
    async def read(kind, filters):
        if mode == "denied" and kind == "receipts":
            return {"success":False,"status":403}
        if mode == "failed_follow_up" and "from" in filters and filters.get("state") == "UNFINISHED":
            raise TimeoutError
        present = kind in {"receipts","shipments"} and (kind != "receipts" or mode != "no_receipts")
        rows = [dict(doc="PRIVATE", material="M", evidence="SENSITIVE", planned=1, actual=0, state="OPEN")] if present else []
        return dict(success=True, data=dict(warehouse="W", day=str(date.today()), rows=rows,
                                            total=len(rows), summary=""))
    agent.documents.side_effect = read
    agent.devices = AsyncMock(return_value=dict(success=True, data=dict(simulation=True, warehouse="VCS-DEMO", devices=[])))
    agent.planner = AsyncMock(side_effect=[Plan(tasks=tasks,analysis=True),dict(checks=["tasks"],follow_up=action)])
    meter = dict(calls=0,missing=int(mode=="unknown_usage"),input=0,output=0,tools=[])
    token = current.set(meter)
    try:
        result = await ask(question)
    finally:
        current.reset(token)
    reads = [call.args[0] for call in agent.documents.await_args_list
             if "from" in call.args[1] and call.args[1].get("state") == "UNFINISHED"]
    assert reads == ([expected] if expected else [])
    assert result["status"] == "PARTIAL"
    assert agent.planner.await_count == (0 if mode=="unknown_usage" else 2)
    assert "PRIVATE" not in str(agent.planner.await_args_list) and "SENSITIVE" not in str(agent.planner.await_args_list)
    if mode=="failed_follow_up":
        assert any(step["status"]=="FAILED" and "补查" in step["label"] for step in meter["_steps"])
