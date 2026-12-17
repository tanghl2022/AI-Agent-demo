import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from wms_agent.local_retrieval import FeatureEncoder, LocalVectors
from wms_agent.apps.warehouse.agent.trace_material import trace_material


def test_feature_index_roundtrip_and_negative():
    encoder = LocalVectors(FeatureEncoder())
    docs = [SimpleNamespace(text="库位核对和盘点"), SimpleNamespace(text="采购交期")]
    saved = encoder.encode_document([dict(text=d.text) for d in docs])
    other = LocalVectors(FeatureEncoder())
    assert other.search(docs, "货位核对和盘库", [], saved) == [docs[0]]
    assert not other.search(docs, "天气预报", [], saved)


async def test_missing_ledger_never_suggests_posting(monkeypatch):
    import importlib
    module = importlib.import_module("wms_agent.apps.warehouse.agent.trace_material")
    monkeypatch.setattr(module, "health_command", AsyncMock(return_value={
        "health":{"rows":[{"code":"M", "available":4}]}, "answer":"调拨5件"}))
    result = await trace_material("M", AsyncMock(return_value={"success":False}), None, None, None)
    assert result["status"] == "PARTIAL" and "调拨5件" not in result["answer"]
    assert "health" not in result and result["steps"]


async def test_workbench_contract():
    from contextlib import asynccontextmanager
    from test_mcp_inventory import serve
    from wms_agent.identity import principal
    from wms_agent.integrations.mcp.config import McpSettings
    from wms_agent.integrations.mcp.client import session
    from wms_mcp.server import create_server
    from wms_mcp.config import ServerSettings

    calls = []
    def upstream(req):
        calls.append(req.url.path)
        assert req.headers["X-Wms-Session"] == "ws_" + "a"*64
        return httpx.Response(200, json={"material":"M"})
    @asynccontextmanager
    async def client():
        async with httpx.AsyncClient(base_url="http://wms/",transport=httpx.MockTransport(upstream)) as http:
            yield http
    app = create_server(ServerSettings(access_token="test", wms_token="test2"), http_client_factory=client)
    async with serve(app.streamable_http_app()) as url:
        config = McpSettings(url=url, token="test")
        async with session(config) as c:
            assert (await c.call_tool("wms_trace", {"code":"M"})).structuredContent["status"] == 403
        marker = principal.set({"_session":"ws_"+"a"*64})
        try:
            async with session(config) as c:
                tools = {t.name:t for t in (await c.list_tools()).tools}
                assert tools["wms_trace"].annotations.readOnlyHint
                assert "wms_workbench" not in tools
                for action in ["strategies","save-strategy","source","hybrid","vector-status","vector-pending","vector-write"]:
                    assert (await c.call_tool("wms_knowledge",{"action":action,"payload":{"base":"A"}})).structuredContent["success"]
                assert tools["wms_documents"].annotations.readOnlyHint
                reply=await c.call_tool("wms_documents",{"kind":"holds","filters":{"material":"M"}})
                assert reply.structuredContent["success"]
                assert (await c.call_tool("wms_documents",{"kind":"holds","filters":{"tenant":"T"}})).structuredContent["status"]==400
                reply = await c.call_tool("wms_documents", {"kind":"../delete","filters":{}})
                assert reply.structuredContent["status"] == 400
                assert (await c.call_tool("wms_trace", {"code":"M"})).structuredContent["success"]
        finally:
            principal.reset(marker)
        assert calls == ["/api/wms/knowledge/"+a for a in ("strategies","save-strategy","source","hybrid","vector-status","vector-pending","vector-write")]+["/api/wms/documents/holds","/api/wms/workbench/ledger"]
