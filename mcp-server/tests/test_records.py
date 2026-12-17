import httpx
import pytest
from types import SimpleNamespace as N
from wms_mcp.config import ServerSettings
from wms_mcp.server import create_server
from wms_mcp.clients.wms_client import WmsClient

SESSION = "ws_" + "a"*64


async def test_records_schema():
    server = create_server(ServerSettings(access_token="agent", wms_token="service"))
    tool = next(t for t in await server.list_tools() if t.name == "wms_inventory_records")
    assert tool.annotations.readOnlyHint and not tool.annotations.destructiveHint
    assert set(tool.inputSchema["properties"]) == {"kind","material","page"}
    assert set(tool.inputSchema["properties"]["kind"]["enum"]) == {"boxstock","lotstock","movements","freezes"}


@pytest.mark.parametrize("case", ["ok","wrong","denied","invalid","missing","auth","path","page"])
async def test_records_boundary(case):
    from wms_mcp.tools.records import records
    calls = []
    def upstream(req):
        calls.append(req)
        assert req.method == "GET" and req.url.path == "/api/wms/records/boxstock"
        assert dict(req.url.params) == {"material":"MAT001","page":"2"}
        assert req.headers["X-Wms-Session"] == SESSION
        assert req.headers["Authorization"] == "Bearer service"
        if case == "denied":
            return httpx.Response(403, text="private")
        row = {"物料":"MAT0010" if case=="wrong" else "MAT001","料箱":"B","库位":"A","分格":"1","批次":"L","数量":3}
        return httpx.Response(200,json={"warehouse":"W","rows":[row],"more":0 if case=="invalid" else False})
    async with httpx.AsyncClient(base_url="http://wms/",headers={"Authorization":"Bearer service"},
                                 transport=httpx.MockTransport(upstream)) as client:
        headers = httpx.Headers({"Authorization":"Bearer bad" if case=="auth" else "Bearer agent",
                                 "X-Wms-Session":"" if case=="missing" else SESSION})
        ctx = N(request_context=N(request=N(headers=headers), lifespan_context=WmsClient(client)))
        result = await records(ctx,"agent","../" if case=="path" else "boxstock","MAT001",0 if case=="page" else 2)
        assert result["success"] == (case=="ok")
        assert len(calls) == int(case not in {"missing","auth","path","page"})
        assert "private" not in str(result)
        if case=="denied":
            assert result["status"] == 403
