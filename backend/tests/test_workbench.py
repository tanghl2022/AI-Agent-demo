import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from wms_agent.apps.knowledge.local_retrieval import FeatureEncoder, LocalVectors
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
    from wms_agent.security.context import principal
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


async def test_records_streamable_http():
    from contextlib import asynccontextmanager
    from test_mcp_inventory import serve
    from wms_agent.security.context import principal
    from wms_agent.integrations.mcp.config import McpSettings
    from wms_agent.integrations.mcp.advice import records_reader
    from wms_agent.apps.warehouse.agent.inventory_records import answer_records
    from wms_mcp.server import create_server
    from wms_mcp.config import ServerSettings

    calls = []
    def upstream(req):
        assert req.headers["X-Wms-Session"] == "ws_" + "a"*64
        assert req.url.params["material"] == "MAT001"
        kind = req.url.path.split("/")[-1]
        calls.append(kind)
        row = {
            "freezes": {"申请时间":"2026-01-01","编号":"Z","数量":1,"状态":"PENDING","备注":"private"},
            "lotstock": {"批次":"B","数量":1,"料箱数":1},
            "boxstock": {"批次":"B","数量":1,"料箱":"X","分格":1,"库位":"A"},
            "movements": {"批次":"B","作业数量":1,"料箱":"X","分格":1,"过账时间":"2026-01-01",
                          "单号":"IN-1","作业":"入库","期初":0,"期末":1,"作业号":"J","经办人":"private"},
        }[kind]
        return httpx.Response(200, json={"warehouse":"W","rows":[{"物料":"MAT001",**row}]*20,"more":True})

    @asynccontextmanager
    async def client():
        async with httpx.AsyncClient(base_url="http://wms/",transport=httpx.MockTransport(upstream)) as http:
            yield http

    server = create_server(ServerSettings(access_token="test",wms_token="service"),http_client_factory=client)
    async with serve(server.streamable_http_app()) as url:
        read = records_reader(McpSettings(url=url, token="test"))
        token = principal.set({"_session":"ws_"+"a"*64,"permissions":["inventory:read"]})
        try:
            for topic in ["冻结申请记录","批次库存","料箱分格","库存流水"]:
                result = await answer_records("MAT001 的"+topic+"有哪些？",read,"W")
                assert result["status"] == "SUCCESS"
                assert "第2页" in result["answer"] and "private" not in result["answer"]
            assert calls == ["freezes","lotstock","boxstock","movements"]
        finally:
            principal.reset(token)
