import pytest
from test_modular_runtime import Model, make_warehouse
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import rule_intent
from wms_agent.apps.warehouse.agent.renderers.stock import render_stock
from wms_agent.apps.warehouse.models.query import StockQueryResult
from evaluations.answer import evaluate_answers, score


async def test_answer_cases():
    report = await evaluate_answers()
    assert len(report["answers"]) >= 50
    assert not [r for r in report["answers"] if not r["passed"]]


def test_renderer_and_negative_controls():
    stock = StockQueryResult("MAT001", 130, 20, 10, 100)
    text, data = render_stock(stock, ["SUMMARY", "FROZEN_QTY", "FROZEN_QTY"])
    assert text == "物料 MAT001：冻结 10。"
    assert data["renderedFields"] == ["frozen_qty"]
    assert data["availableQty"] == 100
    for invalid in (text.replace("10", "11"), text.replace("MAT001", "MAT002"), text + "无依据"):
        assert not score(invalid, ["frozen_qty"], stock)["grounded"]
    full, _ = render_stock(stock, [])
    assert score(full, ["frozen_qty"], stock)["f1"] == 0.4


@pytest.mark.parametrize("text", ["冻结MAT001 30个", "为什么MAT001被冻结了多少", "MAT001冻结30个", "查MAT001库存并冻结10个"])
def test_complex_requests_not_short_circuited(text):
    assert rule_intent(text) is None


async def test_pending_focus_and_next_request():
    class FocusModel(Model):
        async def ainvoke(self, messages):
            if messages[-1][1] == "MAT001":
                return IntentResult(intent="QUERY_STOCK", confidence=1, material_code="MAT001",
                                    query_focus=["SUMMARY"])
            return IntentResult(intent="QUERY_STOCK", confidence=1, query_focus=["RESERVED_QTY"])

    warehouse, _, _ = make_warehouse(FocusModel())
    chat = warehouse.agent_service.chat
    assert (await chat("c", "预占了多少"))["status"] == "CLARIFICATION_REQUIRED"
    assert (await chat("c", "MAT001"))["answer"] == "物料 MAT001：预占 0。"
    assert (await chat("c", "MAT001有多少库存被冻结了"))["answer"] == "物料 MAT001：冻结 0。"
    assert "总库存" in (await chat("c", "查MAT001库存"))["answer"]
    await chat("c", "预占了多少")
    assert (await chat("c", "取消"))["query_focus"] == []
    await chat("c", "预占了多少")
    assert (await chat("c", "查A库位"))["query_focus"] == []


async def test_stream_answer_has_requested_fields_and_single_mcp_call():
    import json
    import httpx
    from types import SimpleNamespace
    from test_mcp_inventory import wms_tools, upstream_ok
    from test_modular_runtime import Audit
    from langgraph.checkpoint.memory import InMemorySaver
    from wms_agent.application import create_app
    from wms_agent.config import Settings
    from wms_agent.apps.warehouse.container import create_warehouse_container

    calls = []

    def upstream(req):
        calls.append(req.url.path)
        return upstream_ok(req)

    async with wms_tools(upstream) as tools:
        warehouse = create_warehouse_container(inventory_client=None, location_client=None,
            chat_model=Model(), checkpointer=InMemorySaver(), audit_service=Audit(), analysis_tools=tools)
        app = create_app(Settings())
        app.state.runtime = SimpleNamespace(warehouse=warehouse)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://agent") as client:
            response = await client.post("/api/agent/chat/stream",
                json={"conversationId":"focus","message":"M001冻结和预占分别是多少"})
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["data"]["answer"] == "物料 M001：冻结 10，预占 20。"
        assert any(ev["data"].get("renderedFields") == ["frozen_qty","reserved_qty"] for ev in events)
        assert calls == ["/api/wms/inventory/M001"]
