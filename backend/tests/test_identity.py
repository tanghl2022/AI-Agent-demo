from time import time
import jwt
from fastapi.testclient import TestClient
from fastapi import Depends
from wms_agent.config import Settings, McpSettings
from wms_agent.security.context import scoped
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
    monkeypatch.setattr("wms_agent.security.identity.access_profile", grants)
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
    url = "/api/ops/activity?start=1&end=1000"
    assert client.get(url,headers=auth()).status_code==403
    assert client.get(url,headers=auth(role="auditor")).json()["count"]==0
    assert client.get(url+"&page=-1",headers=auth(role="auditor")).status_code==422

    from wms_agent.apps.warehouse.api.dependencies import get_agent_service
    from wms_agent.observability.usage import record_usage
    class Chat:
        async def chat(self, **kwargs):
            record_usage(dict(input_tokens=42, output_tokens=7), "model")
            return dict(status="SUCCESS",intent="READ",answer="private answer")
    app.dependency_overrides[get_agent_service]=Chat
    stream=client.post("/api/agent/chat/stream",headers=auth(),json=dict(conversationId="c",message="private question"))
    assert stream.status_code==200 and "private answer" in stream.text
    import json
    done = next(json.loads(line[5:])["data"] for line in stream.text.splitlines()
                if line.startswith("data:") and "private answer" in line)
    assert done["execution"] == dict(calls=1, tools=0, tokens=49, missing=0, steps=[])
    now=int(time()*1000)
    url=f"/api/ops/activity?start={now-10000}&end={now+1000}"
    report=client.get(url,headers=auth(role="auditor")).json()
    assert report["count"]==1 and report["total"]==49
    assert report["recent"][0]["first"]>=0 and "private" not in str(report)
    assert report["recent"][0]["trace"]==stream.headers["x-trace-id"]
    assert client.get(url,headers=auth(role="auditor",warehouse="W2")).json()["count"]==0
