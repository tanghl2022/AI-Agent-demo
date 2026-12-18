from datetime import date
from types import SimpleNamespace as N
import httpx
import pytest
from wms_mcp.config import ServerSettings
from wms_mcp.server import create_server
from wms_mcp.tools.overview import View, batch
from wms_mcp.clients.wms_client import WmsClient


async def test_batch_contract():
    server = create_server(ServerSettings(access_token="agent",wms_token="service"))
    tool = next(t for t in await server.list_tools() if t.name=="wms_overview")
    assert tool.annotations.readOnlyHint and tool.outputSchema
    assert set(tool.inputSchema["properties"]) == {"views"}
    with pytest.raises(ValueError):
        View(kind="../bad", filters={})


@pytest.mark.parametrize("mode", ["ok","bad_auth","expired","partial","timeout"])
async def test_forwarding(mode):
    session = "ws_" + "a"*64
    seen = []
    def upstream(req):
        assert req.headers["X-Wms-Session"] == session
        seen.append(req.url.path)
        if req.url.path.endswith("counts"):
            if mode=="partial":
                return httpx.Response(403,text="private")
            if mode=="timeout":
                raise httpx.ReadTimeout("private")
        return httpx.Response(200,json={"total":0})
    async with httpx.AsyncClient(base_url="http://wms/",transport=httpx.MockTransport(upstream)) as client:
        auth = "Bearer bad" if mode=="bad_auth" else "Bearer agent"
        headers = httpx.Headers({"Authorization":auth,"X-Wms-Session":session})
        ctx=N(request_context=N(request=N(headers=headers),lifespan_context=WmsClient(client)))
        day = "2000-01-01" if mode=="expired" else date.today().isoformat()
        result = await batch(ctx,"agent",[View(kind=k,filters={"from":day,"to":day})
                                          for k in ("receipts","counts")],2)
        assert result["success"] == (mode=="ok")
        assert len(seen) == (0 if mode in {"bad_auth","expired"} else 2)
        if seen:
            assert result["items"][0]["success"] and "private" not in str(result)
