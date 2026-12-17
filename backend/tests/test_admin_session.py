import pytest
from fastapi.testclient import TestClient
from wms_agent.application import create_app
from wms_agent.config import Settings, McpSettings
from wms_agent.security.context import principal


def test_wms_session_is_verified_by_java(monkeypatch):
    token = "ws_" + "a"*64
    async def profile(cfg, who):
        assert principal.get()["_session"] == token
        return dict(tenant="T",warehouse="A",user="bob",role="worker",permissions=["inventory:read"])
    monkeypatch.setattr("wms_agent.security.identity.access_profile",profile)
    app = create_app(Settings(jwt_key="b"*32, mcp=McpSettings(token="fixture")))
    client = TestClient(app)
    result = client.get("/api/agent/access",headers={"Authorization":"Bearer "+token,"X-Wms-Tenant":"other"})
    assert result.status_code == 200 and result.json()["tenant"]=="T"
    assert token not in result.text
    assert client.get("/api/agent/access",headers={"Authorization":"Bearer ws_bad"}).status_code==401
    async def revoked(*args):
        return None
    monkeypatch.setattr("wms_agent.security.identity.access_profile",revoked)
    assert client.get("/api/agent/access",headers={"Authorization":"Bearer "+token}).status_code==401


def test_session_header_excludes_untrusted_scope():
    from types import SimpleNamespace as NS
    from wms_mcp.trace import headers
    token="ws_"+"b"*64
    ctx=NS(request_context=NS(request=NS(headers={"X-Wms-Session":token,"X-Wms-Tenant":"forged"})))
    assert headers(ctx)=={"X-Wms-Session":token}
