"""资源创建失败时必须关闭先前创建的资源。"""
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from wms_agent import bootstrap
from wms_agent.config import Settings


@pytest.mark.asyncio
async def test_runtime_failure_closes_infrastructure_after_mcp_discovery(monkeypatch):
    events = []

    @asynccontextmanager
    async def infrastructure(settings):
        events.append("infra-open")
        try:
            yield SimpleNamespace(audit_pool=object(), chat_model=object(), checkpointer=object())
        finally:
            events.append("infra-close")

    async def discover(settings):
        events.append("discover")
        return ["mcp"]

    def fail_assembly(**kwargs):
        assert kwargs["inventory_client"] is kwargs["location_client"] is None
        assert kwargs["analysis_tools"] == ["mcp"]
        raise RuntimeError("图装配失败")

    monkeypatch.setattr(bootstrap, "create_infrastructure_container", infrastructure)
    monkeypatch.setattr(bootstrap, "discover_wms_tools", discover)
    monkeypatch.setattr(bootstrap, "create_warehouse_container", fail_assembly)
    with pytest.raises(RuntimeError, match="图装配失败"):
        async with bootstrap.create_runtime(Settings()):
            pytest.fail("装配失败不应产生运行时")
    assert events == ["discover", "infra-open", "infra-close"]


@pytest.mark.asyncio
async def test_wms_integration_closes_shared_http_client():
    from wms_agent.integrations.wms.container import create_wms_integration
    from wms_agent.integrations.wms.config import WmsSettings

    async with create_wms_integration(WmsSettings()) as integration:
        client = integration.inventory_client.http_client
        assert integration.location_client.http_client is client
        assert not client.is_closed
    assert client.is_closed


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["pool", "checkpoint", "incompatible"])
async def test_partial_infrastructure_failure_releases_opened_resources(monkeypatch, failure):
    from wms_agent.infrastructure import container
    events = []

    class Pool:
        def __init__(self, *args, **kwargs):
            pass

        async def open(self, *, wait):
            events.append("pool-open")
            if failure == "pool":
                raise RuntimeError("连接失败")

        async def close(self):
            events.append("pool-close")

    if failure == "incompatible":
        monkeypatch.setenv("WMS_CHECKPOINT_PREPROVISIONED", "true")

    class Saver:
        MIGRATIONS = ["first", "second"]

        @property
        def conn(self):
            return self

        async def execute(self, sql):
            assert sql.startswith("SELECT v FROM checkpoint_migrations")
            return self

        async def fetchall(self):
            return [{"v": 0}, {"v": 2}]

        @classmethod
        @asynccontextmanager
        async def from_conn_string(cls, uri):
            events.append("saver-open")
            try:
                yield cls()
            finally:
                events.append("saver-close")

        async def setup(self):
            assert failure != "incompatible"
            raise RuntimeError("建表失败")

    monkeypatch.setattr(container, "AsyncConnectionPool", Pool)
    monkeypatch.setattr(container, "AsyncPostgresSaver", Saver)
    with pytest.raises(RuntimeError):
        async with container.create_infrastructure_container(
            Settings(llm_api_key="test-only", checkpoint_db_uri="postgresql://test/test")
        ):
            pytest.fail("资源失败后不能启动应用")
    expected = ["pool-open", "pool-close"] if failure == "pool" else [
        "pool-open", "saver-open", "saver-close", "pool-close",
    ]
    assert events == expected
