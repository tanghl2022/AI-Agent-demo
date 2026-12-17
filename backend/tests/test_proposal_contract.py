import hmac
import json
import time
from contextlib import asynccontextmanager
import httpx
import pytest
from test_mcp_inventory import serve
from wms_mcp.server import create_server
from wms_mcp.config import ServerSettings
from wms_agent.config import Settings, McpSettings
from wms_agent.security.context import principal
from wms_agent.integrations.mcp.client import discover_wms_tools
from wms_agent.integrations.mcp.proposal import ProposalService


async def test_authorized_proposal(monkeypatch):
    calls = []
    def handler(req):
        envelope = json.loads(req.content)
        assert hmac.digest(b"x"*32,envelope["payload"].encode(),"sha256").hex()==envelope["signature"]
        assert req.headers["x-trace-id"]
        calls.append(json.loads(envelope["payload"]))
        return httpx.Response(200,json=dict(id="P",status="WAITING_APPROVAL"))

    @asynccontextmanager
    async def upstream():
        async with httpx.AsyncClient(base_url="http://wms/",transport=httpx.MockTransport(handler)) as client:
            yield client

    monkeypatch.setenv("MCP_PROPOSALS","true")
    server = create_server(ServerSettings(access_token="m",wms_token="java"),http_client_factory=upstream)
    # The historical adapter is tested only with the injected mock provider.
    from wms_mcp.tools.proposal import register_proposal
    assert not any("proposal" in t.name for t in await server.list_tools())
    register_proposal(server, "m")
    async with serve(server.streamable_http_app()) as url:
        cfg = McpSettings(url=url, token="m")
        assert len(await discover_wms_tools(cfg)) == 2
        svc = ProposalService(Settings(mcp=cfg,proposal_key="x"*32))
        async def start():
            return (await svc.start(thread_id="P",material_code="M",quantity=2))["status"]
        assert await start()=="FAILED"
        token = principal.set(dict(role="operator",permissions=["inventory:read","freeze:request"],tenant="T",warehouse="W",sub="u",exp=time.time()+50))
        try:
            assert await start()=="WAITING_APPROVAL"
            with pytest.raises(ValueError):
                await svc.resume(thread_id="P",approved=True,approver_id="v",remark="")
            assert (await svc.resume(thread_id="P",approved=True,approver_id="u",remark=""))["status"]=="FAILED"
            assert len(calls)==1 and calls[0]["actor"]=="u"
        finally:
            principal.reset(token)
