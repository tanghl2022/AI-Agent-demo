from fastapi.testclient import TestClient
from wms_agent.development.lab import lab_app, ORIGIN, ReadOnly


def test_lab_scope_and_denial(tmp_path, monkeypatch):
    import wms_agent.development.lab as lab
    monkeypatch.setattr(lab, "DIST", tmp_path)
    (tmp_path / "index.html").write_text("<head></head>")
    (tmp_path / "assets").mkdir()
    seen = []

    class Service:
        async def chat(self, **kwargs):
            seen.append(kwargs["request_context"])
            return {"status": "SUCCESS", "answer": "ok"}

    with TestClient(lab_app(Service()), base_url=ORIGIN) as client:
        url = "/api/agent/chat/stream"
        data = {"message": "查询", "conversationId": "c", "tenantId": "other"}
        assert client.post(url, json=data, headers={"Origin": ORIGIN}).status_code == 403
        assert client.get("/").status_code == 200
        assert client.post(url, json=data, headers={"Origin": "http://other"}).status_code == 403
        assert client.post(url, json=data, headers={"Origin": ORIGIN}).status_code == 200
        assert seen[0].tenant_id == "lab" and seen[0].conversation_id == "c"
        assert client.post("/api/workflow/freeze/start", json={}).status_code == 404


async def test_lab_never_starts_freeze():
    assert (await ReadOnly().start())["status"] == "FAILED"


async def test_model_invented_totals_not_rendered():
    from langchain_core.messages import AIMessage
    from test_mcp_inventory import AnalysisModel, wms_tools, upstream_ok
    from wms_agent.apps.warehouse.subagents.inventory_analysis.agent import InventoryAnalysisSubAgent
    model = AnalysisModel([
        AIMessage(content="", tool_calls=[dict(name="wms_query_stock", args={"material_code":"M001"}, id="q")]),
        AIMessage(content="库存999，订单ABC占用90% [E8]")])
    async with wms_tools(upstream_ok) as tools:
        result = await InventoryAnalysisSubAgent(chat_model=model, tools=tools).analyze("分析M001", material_code="M001")
    assert "可用 12，预占 20，冻结 10。[E1]" in result.answer
    assert not any(s in result.answer for s in ("库存999", "订单ABC", "%", "[E8]"))
