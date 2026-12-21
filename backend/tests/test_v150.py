import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.documents import job_filters

JOB = "22905b21-847d-4d6a-9112-4c05fd70c585"


@pytest.mark.parametrize("message,filters", [
    ("查询单号 SO-1 的关联作业明细", {"doc": "SO-1"}),
    ("查询箱号 BX-1 的作业记录", {"q": "BX-1"}),
    (f"查询作业编号 {JOB} 的详情", {"jobId": JOB}),
])
async def test_jobs(chat, message, filters):
    ask, agent, model = chat
    row = dict(doc=JOB, order_no="SO-1", material="M1", lot="L", box="BX-1", dest=None,
               planned=2, actual=None, state="PENDING", evidence="未查到过账流水")
    agent.documents.return_value = dict(success=True, data=dict(warehouse="W", total=1, rows=[row], summary="授权作业"))
    result = await ask(message)
    assert "未查到过账流水" in result["answer"]
    agent.documents.assert_awaited_once_with("jobs", filters)
    model.ainvoke.assert_not_awaited()


@pytest.mark.parametrize("case", ["other", "wrong", "forbidden", "incomplete"])
async def test_scope(chat, case):
    ask, agent, model = chat
    row = dict(doc=JOB, order_no="X" if case=="wrong" else "A", material="M", lot="L", state="DONE",
               planned=1, actual=1, evidence="private")
    agent.documents.return_value = dict(success=True, status=403 if case=="forbidden" else 200,
        data=dict(warehouse="X" if case=="other" else "W", total=0 if case=="incomplete" else 1, rows=[row], summary=""))
    result = await ask("查询单号 A 的作业明细")
    assert result["status"] == "FAILED" and "private" not in result["answer"]


def test_exact():
    assert not job_filters("跨仓查询箱号 X 的作业明细")
    assert not job_filters("查询单号 A 的作业明细并过账")


async def test_job_tool_contract():
    from contextlib import asynccontextmanager
    import httpx
    from test_mcp_inventory import serve
    from wms_mcp.config import ServerSettings
    from wms_mcp.server import create_server
    from wms_agent.integrations.mcp.advice import document_reader
    from wms_agent.integrations.mcp.config import McpSettings

    calls = []

    def upstream(request):
        calls.append((request.url.path, dict(request.url.params)))
        return httpx.Response(200, json={"total": 0, "rows": []})

    @asynccontextmanager
    async def factory():
        async with httpx.AsyncClient(base_url="http://wms/", transport=httpx.MockTransport(upstream)) as client:
            yield client

    server = create_server(ServerSettings(access_token="test", wms_token="java"), http_client_factory=factory)
    async with serve(server.streamable_http_app()) as url:
        read = document_reader(McpSettings(url=url, token="test"))
        assert (await read("jobs", {}))["status"] == 400
        assert (await read("jobs", {"jobId": JOB}))["success"]
        assert (await read("handovers", {"doc": "A", "q": "B"}))["status"] == 400
        assert (await read("handovers", {"doc": "A"}))["success"]
    assert calls == [("/api/wms/documents/jobs", {"jobId": JOB}), ("/api/wms/documents/handovers", {"doc": "A"})]
