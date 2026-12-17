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


async def test_real_java(monkeypatch, tmp_path):
    monkeypatch.setenv("MCP_PROPOSALS","true")
    port = int(os.environ["RELEASE_PROVIDER_PORT"])
    mcp = create_server(ServerSettings(wms_url=f"http://127.0.0.1:{port}",
                                        wms_token="fixture-only", access_token="fixture"))
    from wms_mcp.tools.proposal import register_proposal
    register_proposal(mcp, "fixture")
    async with serve(mcp.streamable_http_app()) as url:
        settings = McpSettings(url=url, token="fixture")
        from wms_agent.security.context import principal
        principal.set(dict(tenant="T",warehouse="W",sub="u",role="reader",permissions=["inventory:read"]))
        tools = {t.name: t for t in await discover_wms_tools(settings)}
        from wms_agent.integrations.mcp.client import session
        async with session(settings) as client:
            for action, ok in [("corpus", True), ("create", False), ("unknown", False)]:
                reply = await client.call_tool("wms_knowledge", {"action": action, "payload": {"base": "test"}})
                assert reply.structuredContent["success"] is ok
        stock = await tools["wms_query_stock"].ainvoke({"material_code": "MAT001"})
        assert stock["data"]["available_qty"] == 100, stock
        loc = await tools["wms_query_locations"].ainvoke({"material_code": "MAT001"})
        assert loc["data"]["locations"] == [{"location_code": "A-01", "quantity": None}]
        service = AgentService(None, advice_reader(settings), ("T", "W"))
        ctx = RequestContext(request_id="r", conversation_id="c", tenant_id="T", warehouse_id="W", user_id="u")
        assert "[SOP F v2]" in (await service.chat("c", "/sop F"))["answer"]
        result = await service.chat("c", "/replenish MAT001", request_context=ctx)
        assert "建议补货 300" in result["answer"] and "最大缺口 50" in result["answer"], result

        activity = await service.chat("c","作业分析与库存健康", request_context=ctx)
        assert activity["status"]=="SUCCESS" and len(activity["activity"])==4 and activity["health"]
        decisions = await service.advice_reader("wms_decisions", "W")
        assert decisions["success"] and decisions["data"]["tenant"] == "T"
        assert decisions["data"]["rows"][0]["offers"] == []
        scenario = next(r["scenarios"] for r in decisions["data"]["rows"] if r["code"] == "MAT002")
        assert scenario == dict(demand7=70, noOrdersGap=65, expeditedGap=0, delayedGap=35, delayedTransferGap=35)
        diagnosis = await service.chat("c", "MAT002 为什么会缺货", request_context=ctx)
        assert "时点错配" in diagnosis["answer"] and "PO002" in diagnosis["answer"], diagnosis
        follow = await service.chat("c", "到货推迟两天呢", request_context=ctx)
        assert "延期两天35件" in follow["answer"] and "MAT001" not in follow["answer"]
        from test_health import QUESTION
        health = AgentService(None, advice_reader(settings), ("T","W"))
        answer = await health.chat("c", QUESTION.replace("一号仓","W"), request_context=ctx.model_copy(
            update={"tenant_id":"T", "warehouse_id":"W"}))
        assert answer["status"] == "SUCCESS", answer
        rows = {row["code"]:row for row in answer["health"]["rows"]}
        assert list(rows)[:2] == ["MAT001","MAT005"]
        assert rows["MAT001"]["slowValue"] == 10000 and rows["MAT005"]["slowQty"] == 5
        assert rows["MAT002"]["peakGap"] == 15 and rows["MAT002"]["turnover"] == 3
        assert rows["MAT003"]["turnover"] is None and rows["MAT004"]["firstDay"] == 4
        assert all(x in answer["answer"] for x in ("P1 MAT002","P2 MAT004","P3 MAT005","PO002"))
        assert "DRAFT" not in answer["answer"]
        from wms_agent.integrations.mcp.proposal import ProposalService
        from wms_agent.config import Settings
        from time import time
        svc = ProposalService(Settings(mcp=settings, proposal_key="x"*32))
        identity = dict(sub="one", tenant="T", warehouse="W", exp=time()+120,role="operator",permissions=["inventory:read","freeze:request"])
        reset = principal.set(identity)
        try:
            start = await svc.start(thread_id="P1",material_code="MAT001",quantity=3)
            assert start["status"]=="WAITING_APPROVAL", start
            principal.set(dict(identity,role="approver",sub="two",permissions=["inventory:read","freeze:approve"]))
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
        from wms_agent.apps.knowledge.index import Index
        from wms_agent.apps.warehouse.agent.investigation import Investigation
        from wms_agent.apps.warehouse.services.mcp_queries import McpQueries
        from wms_agent.apps.warehouse.api.dependencies import get_agent_service, get_freeze_service
        key = "j"*32
        app = create_app(Settings(jwt_key=key, inventory_tool_source="mcp", mcp=settings,
                                  advice_tenant="T001", advice_warehouse="WH001"))
        import shutil
        corpus = tmp_path/"corpus"
        shutil.copytree(Path(__file__).parents[1]/"evaluations/corpus", corpus)
        manifest = corpus/"manifest.json"
        manifest.write_text(manifest.read_text().replace("T001","T").replace("WH001","W"))
        service.investigation = Investigation(Index(manifest),
                                             McpQueries(list(tools.values())))
        app.dependency_overrides[get_agent_service] = lambda: service
        app.dependency_overrides[get_freeze_service] = lambda: svc
        claims = dict(iss="wms",aud="wms-agent",exp=int(time())+120,tenant="T",warehouse="W",
                      sub="u",role="reader")
        def auth(**extra):
            return {"Authorization":"Bearer "+jwt.encode({**claims,**extra},key,algorithm="HS256")}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
            profile = await client.get("/api/agent/access", headers=auth())
            assert profile.status_code == 200, profile.text
            assert {m["code"]: m["label"] for m in profile.json()["menus"]}["home"] == "首页"
            assert "freeze:approve" not in profile.json()["permissions"]
            for extra in (dict(warehouse="other"),dict(tenant="other"),dict(role="approver")):
                assert (await client.get("/api/agent/access",headers=auth(**extra))).status_code == 403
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
            assert denied.status_code == 403
