from datetime import date
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest

from wms_agent.identity import principal
from wms_agent.apps.warehouse.agent.graph.builder import create_agent_main_graph
from wms_agent.apps.warehouse.agent.nodes.agent.context_merge import merge_agent_context
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import create_intent_recognition_node, rule_intent
from wms_agent.apps.warehouse.agent.nodes.agent.parameter_validation import validate_agent_parameters
from wms_agent.apps.warehouse.agent.nodes.agent.route_event import route_event_node
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.apps.warehouse.models.request_context import RequestContext


@pytest.fixture
def chat():
    model = AsyncMock()
    node = create_intent_recognition_node(N(with_structured_output=lambda *a, **kw: model))

    def unexpected(state):
        pytest.fail(str(state.get("intent")))

    graph = create_agent_main_graph(node, merge_agent_context, validate_agent_parameters,
                                    route_event_node, unexpected, unexpected, unexpected,
                                    unexpected, unexpected, inventory_analysis_node=unexpected)
    agent = AgentService(graph)
    agent.documents = AsyncMock(return_value=dict(success=True, data=dict(
        warehouse="W", day=str(date.today()), rows=[], total=0, summary="已核对")))
    agent.rag = N(answer=AsyncMock(return_value="制度依据"), model=model)
    token = principal.set(dict(tenant="T", warehouse="W", sub="u", role="operator"))

    async def ask(text, thread="c"):
        ctx = RequestContext(request_id="r", conversation_id=thread, tenant_id="T", warehouse_id="W", user_id="u")
        return await agent.chat(thread, text, request_context=ctx)

    try:
        yield ask, agent, model
    finally:
        principal.reset(token)


async def test_daily_fast_path(chat):
    ask, agent, model = chat
    assert rule_intent("今天有什么需要我操心的？").intent.value == "DAILY_OVERVIEW"
    assert (await ask("今天有什么需要我操心的？"))["intent"] == "OPERATIONS"
    assert agent.documents.await_count == 7
    model.ainvoke.assert_not_awaited()


@pytest.mark.parametrize("text", ["今天所有仓库情况", "今天仓库情况和昨天比", "今天仓库情况并帮我冻结库存",
                                  "今天仓库 MAT002 情况", "今天仓库情况和上季度比较", "今天仓库情况，执行调拨"])
async def test_model_cannot_expand_scope(chat, text):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="DAILY_OVERVIEW", confidence=1)
    assert (await ask(text))["status"] == "CLARIFICATION_REQUIRED"
    agent.documents.assert_not_awaited()


async def test_semantic_dispatch(chat):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="DAILY_OVERVIEW", confidence=.9)
    assert (await ask("接班了，先盯哪几件事？"))["intent"] == "OPERATIONS"
    model.ainvoke.assert_awaited_once()
    model.ainvoke.return_value = IntentResult(intent="SHIPMENT_OPEN", confidence=.9, material_code="MAT999")
    await ask("MAT002 发不走")
    agent.documents.assert_awaited_with("shipments", {"material":"MAT002", "state":"UNFINISHED"})
    assert model.ainvoke.await_count == 2
    model.ainvoke.return_value = IntentResult(intent="KNOWLEDGE", confidence=.9)
    assert (await ask("领款要带啥证件"))["answer"] == "制度依据"


async def test_followup(chat):
    ask, agent, model = chat
    await ask("MAT002 预占明细")
    await ask("其中有多少已经超期？")
    agent.documents.assert_awaited_with("holds", {"material":"MAT002", "state":"OVERDUE"})
    assert (await ask("其中有多少已经超期？", "other"))["status"] == "CLARIFICATION_REQUIRED"
    model.ainvoke.assert_not_awaited()


async def test_semantic_hold_context_and_topic_reset(chat):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="HOLD_DETAILS", confidence=.9)
    await ask("MAT001 被哪些单子锁住了")
    await ask("那有多少已经超期了？")
    agent.documents.assert_awaited_with("holds", {"material":"MAT001", "state":"OVERDUE"})
    await ask("今天仓库作业分析")
    assert (await ask("那有多少已经超期了？"))["status"] == "CLARIFICATION_REQUIRED"
    assert agent.documents.await_count == 9


@pytest.mark.parametrize("text", ["今天有什么急事要帮我订机票", "今天要先处理客户退货吗", "今天仓库运行情况和其他仓比怎么样"])
def test_unrelated_or_unsupported(text):
    assert rule_intent(text) is None


async def test_ambiguous_holds_no_unfiltered_read(chat):
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="HOLD_DETAILS", confidence=.9, material_code="MAT999")
    assert (await ask("到底是哪些单子锁住了它"))["status"] == "CLARIFICATION_REQUIRED"
    agent.documents.assert_not_awaited()


async def test_wrong_principal(chat):
    ask, agent, model = chat
    mark = principal.set(dict(tenant="T", warehouse="X", sub="u", role="operator"))
    try:
        assert (await ask("今日全仓概览"))["status"] == "CLARIFICATION_REQUIRED"
        agent.documents.assert_not_awaited()
    finally:
        principal.reset(mark)


async def test_stock_metric_beats_document_route(chat):
    ask, agent, model = chat
    agent.agent_graph = N(ainvoke=AsyncMock(return_value={"status":"SUCCESS", "intent":"QUERY_STOCK"}))
    for text in ["MAT001 被预占了多少", "查询 MAT001 的预占量和冻结量分别有几件？"]:
        assert (await ask(text))["intent"] == "QUERY_STOCK"
        assert [f.value for f in rule_intent(text).query_focus][0] == "RESERVED_QTY"
    agent.documents.assert_not_awaited()


async def test_one_timed_classification(chat):
    from wms_agent.telemetry import current
    ask, agent, model = chat
    model.ainvoke.return_value = IntentResult(intent="SHIPMENT_OPEN", confidence=.9)
    record = {"tools": []}
    mark = current.set(record)
    try:
        await ask("MAT002 发不走")
        await ask("今日全仓概览")
        assert [row["ok"] for row in record["tools"] if row["name"] == "intent_dispatch"] == [True]
    finally:
        current.reset(mark)


@pytest.mark.parametrize("question,kind", [
    ("查询 MAT001 的库存流水第2页", "movements"),
    ("MAT001 冻结申请记录第2页", "freezes"),
    ("MAT001 批次库存第2页", "lotstock"),
    ("查看 MAT001 料箱分格明细第2页", "boxstock"),
])
async def test_record_routes(chat, question, kind):
    ask, agent, model = chat
    token = principal.set(dict(tenant="T",warehouse="W",sub="u",role="operator",_session="ws_"+"a"*64))
    try:
        data = dict(warehouse="W", material="MAT001", page=2, kind=kind, rows=[], more=False)
        agent.records = AsyncMock(return_value=dict(success=True,data=data))
        reply = await ask(question)
        assert reply["status"] == "SUCCESS" and "第2页" in reply["answer"]
        agent.records.assert_awaited_once_with(kind, "MAT001", 2)
        agent.documents.assert_not_awaited()
        model.ainvoke.assert_not_awaited()
        data["warehouse"] = "OTHER"
        assert (await ask(question))["status"] == "FAILED"
        agent.records.return_value = dict(success=False,status=403)
        assert "权限" in (await ask(question))["answer"]
    finally:
        principal.reset(token)


async def test_records_no_session(chat):
    ask, agent, model = chat
    agent.records = AsyncMock()
    assert (await ask("MAT001 库存流水"))["status"] == "CLARIFICATION_REQUIRED"
    agent.records.assert_not_called()


async def test_vcs_graph_isolated(chat):
    ask, agent, model = chat
    agent.devices = AsyncMock(return_value=dict(success=True, data=dict(
        simulation=True,warehouse="VCS-DEMO",devices=[dict(id="AGV02",type="AGV",state="OFFLINE",
        collectedAt="2026-01-01T00:00:00Z",position="secret")])) )
    reply = await ask("AGV02 现在在哪？")
    assert "离线" in reply["answer"] and "secret" not in reply["answer"] and "非现场" in reply["answer"]
    agent.devices.assert_awaited_once_with("vcs_device_status", {"device_id":"AGV02"})
    assert "只读" in (await ask("重启 AGV02"))["answer"]
    agent.devices.assert_awaited_once()
    agent.documents.assert_not_called()
    model.ainvoke.assert_not_called()
