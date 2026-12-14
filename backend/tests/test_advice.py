from contextlib import asynccontextmanager
import httpx
import pytest
from test_mcp_inventory import serve
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.integrations.mcp.advice import advice_reader
from wms_agent.integrations.mcp.config import McpSettings
from wms_mcp.server import create_server
from wms_mcp.config import ServerSettings


@asynccontextmanager
async def agent(handler, token="test"):
    @asynccontextmanager
    async def upstream():
        async with httpx.AsyncClient(base_url="http://wms/", transport=httpx.MockTransport(handler)) as client:
            yield client
    server = create_server(ServerSettings(access_token="test", wms_token="java"), http_client_factory=upstream)
    async with serve(server.streamable_http_app()) as url:
        yield AgentService(None, advice_reader(McpSettings(url=url, token=token)))


@pytest.mark.parametrize("topic,status", [("F","SUCCESS"), ("X","FAILED")])
async def test_sop_contract(topic, status):
    async with agent(lambda req: httpx.Response(200, json=dict(topic=topic, revision=2,
                     title="冻结", content="需复核"))) as service:
        probe = await service.advice_reader("wms_sop", "F")
        assert probe.get("success"), probe
        result = await service.chat("c", "/sop F")
        assert result["status"] == status
        assert ("[SOP F v2]" in result["answer"]) == (topic == "F")


async def test_invalid_token_fails_closed():
    calls = []
    async with agent(lambda req: calls.append(req), token="bad") as service:
        assert (await service.chat("c", "/sop F"))["status"] == "FAILED"
        assert not calls


async def test_supply_scope_and_contract():
    from wms_agent.apps.warehouse.models.request_context import RequestContext
    ctx = RequestContext(request_id="r", conversation_id="c", tenant_id="t", warehouse_id="w", user_id="u")
    calls = []
    def upstream(req):
        calls.append(req.url.path)
        return httpx.Response(200, json=dict(materialCode="M001", planDate="2026-12-14",
            availableQty=100, dailyQty=50, safetyQty=50, leadDays=3, incoming7d=0, suggestedQty=300, peakGap=50))

    async with agent(upstream) as service:
        service.advice_scope = ("t", "w")
        for identity in (None, ctx.model_copy(update={"warehouse_id": "other"}),
                         ctx.model_copy(update={"tenant_id": "other"})):
            assert (await service.chat("c", "/replenish M001", request_context=identity))["status"] == "FAILED"
        assert not calls
        result = await service.chat("c", "/replenish M001", request_context=ctx)
        assert "建议补货 300" in result["answer"] and "最大缺口 50" in result["answer"]
        assert calls == ["/api/wms/advice/replenishment/M001"]
        assert (await service.chat("c", "/replenish OTHER", request_context=ctx))["status"] == "FAILED"


@pytest.mark.parametrize("message", ["查询制度 FREEZE", "查看 FREEZE 的操作规程", "查一下SOP FREEZE？"])
async def test_natural_sop(message):
    async with agent(lambda req: httpx.Response(200, json=dict(topic="FREEZE", revision=3,
                     title="核查", content="需复核"))) as service:
        answer = await service.chat("q", message)
        assert "[SOP FREEZE v3]" in answer["answer"]


def test_advice_never_matches_suffix():
    from wms_agent.apps.warehouse.agent.advice import parse_advice
    for question in ["查询制度 FREEZE 并执行冻结", "查看 F 的操作规程，批准申请", "冻结MAT001 20个"]:
        assert parse_advice(question) == question


@pytest.mark.parametrize("missing,status", [(set(), "SUCCESS"), ({"sop"}, "PARTIAL"),
                                           ({"replenishment"}, "PARTIAL"), ({"sop","replenishment"}, "FAILED")])
async def test_joint_review(missing, status):
    from wms_agent.apps.warehouse.models.request_context import RequestContext
    ctx = RequestContext(request_id="r", conversation_id="c", tenant_id="t", warehouse_id="w", user_id="u")
    calls = []

    def upstream(request):
        kind = request.url.path.split("/")[-2]
        calls.append(kind)
        if kind in missing:
            return httpx.Response(404)
        if kind == "sop":
            return httpx.Response(200, json=dict(topic="SUPPLY", revision=2, title="补货", content="复核"))
        return httpx.Response(200, json=dict(materialCode="MAT002", planDate="2026-12-14",
            availableQty=5, dailyQty=10, safetyQty=5, leadDays=2, incoming7d=70, suggestedQty=0, peakGap=15))

    async with agent(upstream) as service:
        service.advice_scope = ("t", "w")
        question = "查询MAT002补货建议及制度"
        assert (await service.chat("c", question))["status"] == "FAILED" and not calls
        result = await service.chat("c", question, request_context=ctx)
        assert sorted(calls) == ["replenishment", "sop"]
        assert result["status"] == status
        assert ("最大缺口 15" in result["answer"]) == ("replenishment" not in missing)
        assert ("[SOP SUPPLY v2]" in result["answer"]) == ("sop" not in missing)
