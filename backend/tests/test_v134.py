"""用运行库同契约替身验证管理权限、发布、冲突与请求隔离。"""
from types import SimpleNamespace
from fastapi import HTTPException, Response
import pytest

from wms_agent.apps.skills.publication import Publication, Conflict
from wms_agent.apps.warehouse.agent.planning.investigation_skills import catalog
from wms_agent.apps.warehouse.api.skills_router import manage, SkillRequest
from wms_agent.security.context import principal


class Versions:
    def __init__(self):
        self.rows = {}

    async def history(self, scope):
        return self.rows.get(scope, [])

    async def latest(self, scope):
        return next(iter(await self.history(scope)), None)

    async def append(self, scope, expected, row):
        if len(await self.history(scope)) != expected:
            return False
        self.rows.setdefault(scope, []).insert(0, row)
        return True


async def test_publish_rollback_and_scope():
    service = Publication(catalog, Versions())
    scope = ("T", "W")
    read = service.reader(scope)
    original = await read()
    await service.publish(scope, "admin", 0, "stock", "更新")
    assert await read() is original
    assert (await service.reader(scope)()).methods(["stock"]) == ("更新",)
    for other in [("T", "W2"), ("T2", "W")]:
        assert (await service.reader(other)()) == original
    with pytest.raises(Conflict):
        await service.publish(scope, "admin", 0, "stock", "过期")
    await service.publish(scope, "admin", 1, "stock", original.methods(["stock"])[0])
    assert await service.reader(scope)() == original
    history = (await service.list_versions(scope))["history"]
    assert [row["revision"] for row in history] == [2, 1]


@pytest.mark.parametrize("key,body", [("write","x"), ("stock"," "), ("holds","x"*5000)])
async def test_invalid_update(key, body):
    with pytest.raises(ValueError):
        await Publication(catalog, Versions()).publish(("T","W"), "user", 0, key, body)


@pytest.mark.parametrize("admin,forged,expected", [(False,False,403),(True,True,400),(True,False,200)])
async def test_admin_guard(admin, forged, expected):
    token = principal.set(dict(permissions=["admin:ai"] if admin else []))
    try:
        ctx = SimpleNamespace(tenant_id="T", warehouse_id="W", user_id="U")
        service = SimpleNamespace(skills=Publication(catalog, Versions()))
        payload = dict(name="stock", body="方法", revision=0)
        if forged:
            payload["warehouse"] = "W2"
        body = SkillRequest(conversationId="test", message="publish", payload=payload)
        try:
            assert await manage(body, Response(), service, ctx) == {"revision": 1}
            assert expected == 200
        except HTTPException as error:
            assert error.status_code == expected
    finally:
        principal.reset(token)

async def test_http_contract_and_stale_editor():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from wms_agent.apps.warehouse.api.skills_router import router
    from wms_agent.apps.warehouse.api.dto.chat import ChatRequest
    from wms_agent.apps.warehouse.api.dependencies import get_agent_service, get_request_context
    app = FastAPI()
    app.include_router(router)
    service = SimpleNamespace(skills=Publication(catalog, Versions()))

    def identity(body: ChatRequest):
        return SimpleNamespace(tenant_id="T", warehouse_id="W", user_id="verified")

    app.dependency_overrides[get_request_context] = identity
    app.dependency_overrides[get_agent_service] = lambda: service
    token = principal.set(dict(permissions=["admin:ai"]))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            payload = dict(conversationId="test", message="publish",
                           payload=dict(revision=0, name="stock", body="新方法"))
            path = "/api/agent/skills"
            assert (await client.post(path, json=payload)).status_code == 200
            assert (await client.post(path, json=payload)).status_code == 409
            reply = await client.post(path, json=dict(conversationId="test", message="list"))
            assert reply.headers["cache-control"] == "no-store"
            assert reply.json()["history"][0]["author"] == "verified"
            assert not await service.skills.versions.latest(("T", "other"))
    finally:
        principal.reset(token)
