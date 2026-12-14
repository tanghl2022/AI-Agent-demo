from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from wms_agent.application import create_app
from wms_agent.config import Settings

DEV = dict(app_env="development", dev_auth_enabled=True, dev_user_id="u",
           dev_tenant_id="t", dev_warehouse_id="w")
HEADERS = {"origin": "http://localhost:5173", "x-forwarded-for": "127.0.0.1"}
BODY = {"conversationId": "dev", "message": "分析MAT002", "userId": "fake"}


def test_config_fails_closed():
    with pytest.raises(ValueError):
        Settings(**{**DEV, "app_env": "production"})
    with pytest.raises(ValueError):
        Settings(**{**DEV, "dev_user_id": " "})
    assert "/api/dev/context-check" not in [getattr(r, "path", None) for r in create_app(Settings()).routes]


def test_local_chat_context():
    seen = []

    class Chat:
        async def chat(self, **kwargs):
            seen.append(kwargs["request_context"])
            return {"status": "SUCCESS", "answer": "ok"}

    @asynccontextmanager
    async def runtime(settings):
        yield SimpleNamespace(warehouse=SimpleNamespace(agent_service=Chat()))

    app = create_app(Settings(**DEV), runtime_factory=runtime)
    for ip in ("127.0.0.1", "192.0.2.1"):
        with TestClient(app, base_url="http://127.0.0.1:8000", client=(ip, 1001)) as client:
            for url in ("/api/agent/chat", "/api/agent/chat/stream"):
                for bad in ({}, {"origin":"https://other"}, {"x-forwarded-for":"192.0.2.2"}):
                    headers = {**HEADERS, **bad} if bad else {}
                    assert client.post(url, headers=headers, json=BODY).status_code == 403
                response = client.post(url, headers=HEADERS, json=BODY)
                assert response.status_code == (200 if ip == "127.0.0.1" else 403)
    assert len(seen) == 2
    for item in seen:
        assert (item.user_id,item.tenant_id,item.warehouse_id,item.conversation_id) == ("u","t","w","dev")
