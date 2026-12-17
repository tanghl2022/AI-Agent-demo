import pytest
from wms_agent.apps.warehouse.agent.devices import answer_devices, device_question


@pytest.mark.parametrize("question", ["重启堆垛机 ST01", "请复位输送线", "把 AGV01 切换到手动模式",
                                    "控制 PLC", "堆垛机把料箱搬到出库口", "帮我停止传送带"])
async def test_no_controls(question):
    assert device_question(question)
    async def forbidden(*args):
        pytest.fail("control request reached tool")
    assert "只读" in (await answer_devices(question, forbidden))["answer"]


@pytest.mark.parametrize("question", ["MAT001库存", "今天仓库运行情况", "库存流水", "查询 MAT001 库位"])
def test_other_routes(question):
    assert not device_question(question)


async def test_off_and_failure():
    assert "未启用" in (await answer_devices("设备运行情况", None))["answer"]
    async def down(*args):
        raise TimeoutError
    assert (await answer_devices("设备运行情况", down))["status"] == "FAILED"


@pytest.mark.parametrize("text", ["查询 ST01 的库存", "查询 AGV01 库位", "CV01 批次库存", "AGV01 库存流水"])
def test_stock_code_is_not_device(text):
    assert not device_question(text)


@pytest.mark.parametrize("text", ["设备有哪些？", "查看设备列表", "当前活动告警", "设备都正常吗？"])
def test_general_queries(text):
    assert device_question(text)


async def test_stale_positions_hidden():
    async def read(*args):
        return {"success":True,"data":{"simulation":True,"warehouse":"VCS-DEMO","devices":[
            dict(id="ST01",type="STACKER",state="RUNNING",position="PRIVATE",collectedAt="2024-01-01T00:00:00Z")]}}
    result = await answer_devices("ST01 运行状态", read)
    assert "过期" in result["answer"] and "PRIVATE" not in result["answer"]


async def test_mcp_identity_isolation(monkeypatch):
    from contextlib import asynccontextmanager
    from wms_agent.security.context import principal
    from wms_agent.integrations.mcp import client
    from wms_agent.integrations.mcp.config import McpSettings
    from wms_agent.integrations.mcp.devices import device_reader
    seen = []
    @asynccontextmanager
    async def transport(url, *, http_client):
        seen.append(http_client.headers)
        raise ValueError("offline")
        yield
    monkeypatch.setattr(client,"streamable_http_client",transport)
    token = principal.set({"_session":"ws_"+"a"*64,"permissions":["inventory:read"]})
    try:
        read = device_reader(McpSettings(token="test-vcs"))
        assert not (await read("vcs_device_overview", {}))["success"]
        assert len(seen) == 1 and seen[0]["authorization"] == "Bearer test-vcs"
        assert not any(k.startswith("x-wms-") for k in seen[0])
    finally:
        principal.reset(token)
