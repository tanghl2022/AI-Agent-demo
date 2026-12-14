"""Run with pytest explicitly against the loopback ReleaseProvider test fixture."""
import os
from test_mcp_inventory import serve
from wms_mcp.server import create_server
from wms_mcp.config import ServerSettings
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.integrations.mcp.advice import advice_reader
from wms_agent.integrations.mcp.client import discover_wms_tools
from wms_agent.integrations.mcp.config import McpSettings


async def test_real_java(monkeypatch):
    monkeypatch.setenv("MCP_PROPOSALS","true")
    port = int(os.environ["RELEASE_PROVIDER_PORT"])
    mcp = create_server(ServerSettings(wms_url=f"http://127.0.0.1:{port}",
                                        wms_token="fixture-only", access_token="fixture"))
    async with serve(mcp.streamable_http_app()) as url:
        settings = McpSettings(url=url, token="fixture")
        tools = {t.name: t for t in await discover_wms_tools(settings)}
        stock = await tools["wms_query_stock"].ainvoke({"material_code": "MAT001"})
        assert stock["data"]["available_qty"] == 100, stock
        loc = await tools["wms_query_locations"].ainvoke({"material_code": "MAT001"})
        assert loc["data"]["locations"] == [{"location_code": "A-01", "quantity": None}]
        service = AgentService(None, advice_reader(settings), ("t", "w"))
        ctx = RequestContext(request_id="r", conversation_id="c", tenant_id="t", warehouse_id="w", user_id="u")
        assert "[SOP F v2]" in (await service.chat("c", "/sop F"))["answer"]
        result = await service.chat("c", "/replenish MAT001", request_context=ctx)
        assert "建议补货 300" in result["answer"] and "最大缺口 50" in result["answer"], result

        from wms_agent.integrations.mcp.proposal import ProposalService
        from wms_agent.config import Settings
        from wms_agent.identity import principal
        from time import time
        svc = ProposalService(Settings(mcp=settings, proposal_key="x"*32))
        identity = dict(sub="one", tenant="T", warehouse="W", exp=time()+120,role="operator")
        reset = principal.set(identity)
        try:
            start = await svc.start(thread_id="P1",material_code="MAT001",quantity=3)
            assert start["status"]=="WAITING_APPROVAL", start
            principal.set(dict(identity,role="approver",sub="two"))
            assert (await svc.send("inspect","P1"))["quantity"] == 3
            for _ in range(2):
                result = await svc.resume(thread_id="P1",approved=True,approver_id="two",remark="通过")
                assert result["status"]=="APPROVED",result
            stock = await tools["wms_query_stock"].ainvoke({"material_code":"MAT001"})
            assert stock["data"]["available_qty"]==97
        finally:
            principal.reset(reset)

        import httpx
        import jwt
        import json
        from pathlib import Path
        from wms_agent.application import create_app
        from wms_agent.knowledge import Index
        from wms_agent.apps.warehouse.agent.investigation import Investigation
        from wms_agent.apps.warehouse.services.mcp_queries import McpQueries
        from wms_agent.apps.warehouse.api.dependencies import get_agent_service, get_freeze_service
        key = "j"*32
        app = create_app(Settings(jwt_key=key, inventory_tool_source="mcp", mcp=settings,
                                  advice_tenant="T001", advice_warehouse="WH001"))
        service.investigation = Investigation(Index(Path(__file__).parents[1]/"evaluations/corpus/manifest.json"),
                                             McpQueries(list(tools.values())))
        app.dependency_overrides[get_agent_service] = lambda: service
        app.dependency_overrides[get_freeze_service] = lambda: svc
        claims = dict(iss="wms",aud="wms-agent",exp=int(time())+120,tenant="T001",warehouse="WH001",
                      sub="u",role="reader")
        def auth(**extra):
            return {"Authorization":"Bearer "+jwt.encode({**claims,**extra},key,algorithm="HS256")}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
            response = await client.post("/api/agent/chat/stream",headers=auth(),
                json=dict(conversationId="c",message="/investigate MAT001 冻结"))
            assert response.status_code==200,response.text
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            for event_type in ("tool_start","tool_end"):
                names = [evt["data"]["toolName"] for evt in events if evt["eventType"]==event_type]
                assert len(names)==3 and set(names)=={"库存","制度","库位"}
            answer = events[-1]["data"]["answer"]
            assert all(x in answer for x in ("可用 97","A-01","FREEZE v1")),answer
            assert events[-1]["requestId"]==response.headers["x-trace-id"]
            denied = await client.post("/api/workflow/freeze/start",headers=auth(role="operator"),
                json=dict(threadId="wrong",materialCode="MAT001",quantity=1))
            assert denied.json()["status"]=="FAILED"
