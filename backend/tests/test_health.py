import inspect
from datetime import date
import pytest
from wms_agent import bootstrap
from wms_agent.config import Settings
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.models.request_context import RequestContext

QUESTION = "帮我分析一号仓最近 30 天的库存健康情况，找出资金占用最高的呆滞物料、未来七天可能缺货的物料，并结合现有在途采购订单，给出处理建议和优先级。"


def test_mcp_only():
    with pytest.raises(ValueError):
        Settings(inventory_tool_source="local")
    assert "create_wms_integration" not in inspect.getsource(bootstrap.create_runtime)


@pytest.mark.parametrize("case", ["success","anonymous","scope","warehouse","version","missing","stale","wrong_code","duplicate"])
async def test_health(case):
    calls = []
    async def read(tool, code):
        calls.append(tool)
        age = tool == "wms_aging"
        row = dict(code="M1", oldestDays=90, slowValue=210, slowQty=2, turnover=None) if age else dict(
            code="M2" if case=="wrong_code" else "M1", available=2, demand30=60, firstDay=2, peakGap=2,
            priority="P1", orders=[dict(orderNo="PO1", confirmed=True, day=2, quantity=15)])
        return dict(success=case!="missing",data=dict(tenant="t", warehouse=code,
            day="2020-01-01" if case=="stale" else date.today().isoformat(),
            version="old" if age and case=="version" else "v1", rows=[row,row] if case=="duplicate" else [row]))
    ctx = RequestContext(request_id="r", conversation_id="c", tenant_id="t",
                         warehouse_id="WH002" if case=="scope" else "WH001", user_id="u")
    result = await AgentService(None, read, ("t","WH001")).chat("c",
        QUESTION.replace("一号仓","二号仓") if case=="warehouse" else QUESTION,
        request_context=None if case=="anonymous" else ctx)
    if case in {"anonymous","scope","warehouse"}:
        assert not calls
    else:
        assert sorted(calls)==["wms_aging","wms_shortage"]
    if case=="success":
        assert all(x in result["answer"] for x in ["P1","PO1","210.00","不可计算"])
    else:
        assert "health" not in result and "M1" not in result["answer"]

@pytest.mark.parametrize("tool,path", [("wms_aging","aging"),("wms_shortage","shortage"),("wms_decisions","decisions"),("wms_activity","activity")])
async def test_health_contract(tool,path):
    import httpx
    from test_advice import agent
    requests = []
    def upstream(request):
        requests.append(request.url.path)
        return httpx.Response(200, json={"rows":[]})
    async with agent(upstream) as service:
        assert await service.advice_reader(tool,"WH001") == {"success":True,"data":{"rows":[]}}
    async with agent(upstream, token="bad") as service:
        assert not (await service.advice_reader(tool,"WH001"))["success"]
    assert requests == [f"/api/wms/advice/{path}/WH001"]


@pytest.mark.parametrize("message,expected", [
    ("查询物料 123 的库存健康", "123"),
    ("查询 M1 的库龄", "M1"),
    ("查询物料 WH123 的库存健康", "WH123"),
    ("查询物料 M9 的库存健康", None),
    ("M1 M2 的库存健康", None),
])
async def test_focus_material(message, expected):
    async def read(tool, warehouse):
        rows = []
        for code in ["M1","123","WH123"]:
            rows.append(dict(code=code, oldestDays=100, slowValue=90, slowQty=3, turnover=0)
                        if tool=="wms_aging" else dict(code=code, available=3, demand30=0, firstDay=0,
                        peakGap=0, priority="P3", orders=[]))
        return dict(success=True, data=dict(day=date.today().isoformat(), version="rev1",
                    tenant="t",warehouse=warehouse,rows=rows))
    ctx = RequestContext(request_id="r",conversation_id="c",tenant_id="t",warehouse_id="WH001",user_id="u")
    result = await AgentService(None, read, ("t","WH001")).chat("c",message,request_context=ctx)
    if expected:
        assert [r["code"] for r in result["health"]["rows"]] == [expected]
        assert result["health"]["version"] == "rev1"
        assert result["health"]["rows"][0]["action"] in result["answer"]
    else:
        assert "health" not in result and "P3" not in result["answer"]


async def test_startup_requires_jwt():
    with pytest.raises(ValueError, match="WMS_JWT_KEY.*start-lab"):
        async with bootstrap.create_lifespan(Settings(),bootstrap.create_runtime)(None):
            pytest.fail("生产服务不应在没有认证配置时启动")
