from time import time
import jwt
from fastapi.testclient import TestClient
from fastapi import Depends
from wms_agent.config import Settings, McpSettings
from wms_agent.identity import scoped
from wms_agent.application import create_app
from wms_agent.apps.warehouse.api.dependencies import get_request_context

KEY = "a"*32


def auth(**changes):
    claims = dict(iss="wms", aud="wms-agent", sub="u", exp=int(time())+300, role="reader",tenant="T",warehouse="W")
    return {"Authorization":"Bearer "+jwt.encode({**claims, **changes}, KEY, algorithm="HS256")}


def test_scope(monkeypatch):
    async def grants(settings, who):
        if who["tenant"]!="T" or who["warehouse"] not in {"W","W2"} or who["role"] not in {"reader","auditor"}:
            return None
        return {"permissions":["monitor:read" if who["role"]=="auditor" else "inventory:read"]}
    monkeypatch.setattr("wms_agent.identity.access_profile", grants)
    app = create_app(Settings(jwt_key=KEY, inventory_tool_source="mcp", mcp=McpSettings(token="secret"),
                              advice_tenant="T",advice_warehouse="W"))
    @app.post("/test")
    def who(body: dict, ctx=Depends(get_request_context)):
        return [ctx.user_id,scoped(ctx.conversation_id)]
    client = TestClient(app)
    def call(headers):
        return client.post("/test",headers=headers,json=dict(conversationId="same",message="x",userId="spoof"))
    for headers in ({},auth(exp=0),auth(aud="other")):
        assert call(headers).status_code == 401
    for headers in (auth(tenant="X"), auth(warehouse="X"), auth(role="root")):
        assert call(headers).status_code == 403
    assert client.get("/api/ops/metrics", headers=auth(permissions=["monitor:read"])).status_code == 403
    assert call(auth()).json()[0] == "u"
    assert call(auth()).json()[1] != call(auth(sub="v")).json()[1]
    assert client.get("/api/ops/metrics", headers=auth()).status_code == 403
    assert client.get("/api/ops/metrics",headers=auth(role="auditor")).json()["count"] == 5
    assert client.get("/api/ops/metrics",headers=auth(role="auditor",warehouse="W2")).json()["count"] == 0
