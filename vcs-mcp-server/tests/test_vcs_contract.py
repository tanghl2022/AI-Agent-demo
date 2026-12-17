import pytest
from vcs_mcp.server import create_server
from vcs_mcp.config import Settings


async def test_contract():
    server = create_server(Settings("a"*32,"b"*64))
    tools = await server.list_tools()
    assert {t.name for t in tools} == {"vcs_device_overview","vcs_device_status","vcs_active_alarms"}
    for tool in tools:
        assert tool.annotations.readOnlyHint and not tool.annotations.destructiveHint
        assert set(tool.inputSchema["properties"]) == ({"device_id"} if tool.name=="vcs_device_status" else set())


def test_no_default_keys():
    with pytest.raises(ValueError):
        Settings("","")



@pytest.mark.parametrize("payload", [
    {"simulation":False,"warehouse":"VCS-DEMO","devices":[]},
    {"simulation":True,"warehouse":"WH001","devices":[]},
    {"simulation":True,"warehouse":"VCS-DEMO","devices":[{"id":"ST01"}]},
])
async def test_reject_mislabeled_payload(payload):
    import httpx
    from vcs_mcp.clients.vcs_client import fetch
    async with httpx.AsyncClient(base_url="http://localhost/", transport=httpx.MockTransport(
            lambda req: httpx.Response(200,json=payload))) as http:
        assert (await fetch(http))["error"] == "INVALID_RESPONSE"
