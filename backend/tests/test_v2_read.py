import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_mcp_inventory import wms_tools
from test_modular_runtime import Model, Audit, make_warehouse
from wms_agent.apps.warehouse.container import create_warehouse_container
from wms_agent.apps.warehouse.agent.events.event_context import set_event_publisher, reset_event_publisher
from wms_agent.apps.warehouse.agent.events.event_publisher import AgentEventPublisher
from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
from wms_agent.integrations.wms.inventory_client import WmsInventoryClient
from wms_agent.integrations.wms.location_client import WmsLocationClient


@pytest.mark.parametrize("command", ["查询 MAT001 库存", "查MAT001库位"])
@pytest.mark.parametrize("case,expected", [
    ("empty", "未查询到该物料"), ("timeout", "超时"), ("offline", "暂时不可用"),
    ("server", "暂时不可用"), ("invalid", "格式异常"), ("bad", "查询失败"),
    ("forbidden", "无权"), ("route", "查询失败")])
async def test_read_errors(command, case, expected):
    def response(req):
        if case == "timeout":
            raise httpx.ReadTimeout("private")
        if case == "offline":
            raise httpx.ConnectError("private")
        if case == "empty":
            return httpx.Response(400, json={"success": False, "message": "物料库存不存在，materialCode=MAT001"})
        return httpx.Response({"bad":400, "route":404, "server":503, "forbidden":403}.get(case, 200), text="private")

    publisher = AgentEventPublisher("r","c")
    token = set_event_publisher(publisher)
    try:
        async with httpx.AsyncClient(base_url="http://wms", transport=httpx.MockTransport(response)) as http:
            service = create_warehouse_container(inventory_client=WmsInventoryClient(http),
                location_client=WmsLocationClient(http), chat_model=Model(),
                checkpointer=InMemorySaver(), audit_service=Audit()).agent_service
            result = await service.chat("c", command)
    finally:
        reset_event_publisher(token)
    assert result["status"] == "FAILED" and expected in result["answer"]
    assert "private" not in result["answer"]
    events = [publisher.queue.get_nowait() for _ in range(publisher.queue.qsize())]
    start, end = [e for e in events if e.event_type in ("tool_start", "tool_end")]
    assert start.data["toolCallId"] == end.data["toolCallId"]
    assert end.status == "FAILED" and end.data["errorCode"] == result["error_code"]


async def test_fixed_mcp_queries_never_fallback():
    def response(req):
        if req.url.path.endswith("EMPTY"):
            return httpx.Response(400,json={"message":"物料库存不存在，materialCode=EMPTY"})
        if "/location/" in req.url.path:
            return httpx.Response(200,json={"materialCode":"A","locations":["L1"]})
        return httpx.Response(200,json=dict(materialCode="A", totalQty=0, availableQty=0, frozenQty=0, reservedQty=0))

    async with wms_tools(response) as tools:
        service = create_warehouse_container(inventory_client=None, location_client=None,
            chat_model=Model(), checkpointer=InMemorySaver(), audit_service=Audit(), analysis_tools=tools).agent_service
        assert "未查询到该物料" in (await service.chat("c","查EMPTY库存"))["answer"]
        zero = await service.chat("c","查A库存")
        assert "可用库存 0" in zero["answer"] and zero["error_code"] is None
        assert "未知" in (await service.chat("c","查A库位"))["answer"]


@pytest.mark.parametrize("next_turn,intent", [("算了，不用了","CANCEL"),("查MAT002库存","QUERY_STOCK"),
                                             ("帮我查一下MAT002冻结了多少","QUERY_STOCK")])
async def test_pending_freeze_control(next_turn, intent):
    class Pending(Model):
        calls = 0
        async def ainvoke(self, messages):
            self.calls += 1
            return IntentResult(intent="FREEZE_INVENTORY", material_code="MAT001", confidence=1)

    model = Pending()
    warehouse, inventory, _ = make_warehouse(model)
    first = await warehouse.agent_service.chat("pending","冻结MAT001")
    assert first["pending_intent"] == "FREEZE_INVENTORY"
    result = await warehouse.agent_service.chat("pending", next_turn)
    assert result["intent"] == intent and model.calls == 1
    assert result["pending_intent"] is None and not result["missing_parameters"]
    assert result["material_code"] == (None if intent == "CANCEL" else "MAT002")
    assert result["status"] == ("CANCELLED" if intent == "CANCEL" else "SUCCESS")
    assert not inventory.executions and not result.get("workflow_instance_id")


def test_missing_record_ends_chat_and_stream_without_stale_errors():
    import json
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from wms_agent.application import create_app
    from wms_agent.config import Settings

    @asynccontextmanager
    async def runtime(settings):
        def missing(req):
            return httpx.Response(400, json={"message": "物料库存不存在，materialCode=MAT001"})
        async with httpx.AsyncClient(base_url="http://wms", transport=httpx.MockTransport(missing)) as http:
            yield SimpleNamespace(warehouse=create_warehouse_container(
                inventory_client=WmsInventoryClient(http), location_client=WmsLocationClient(http),
                chat_model=Model(), checkpointer=InMemorySaver(), audit_service=Audit()))

    with TestClient(create_app(Settings(), runtime_factory=runtime)) as client:
        body = {"conversationId": "demo", "message": "查MAT001库存"}
        assert client.post("/api/agent/chat", json=body).json()["errorCode"] == "NOT_FOUND"
        stream = client.post("/api/agent/chat/stream", json=body)
        events = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["data"]["errorCode"] == "NOT_FOUND"
        assert "未查询到" in events[-1]["data"]["answer"]
        body["message"] = "取消"
        assert client.post("/api/agent/chat", json=body).json()["errorCode"] is None
