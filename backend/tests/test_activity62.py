import asyncio
from types import SimpleNamespace as NS
from wms_agent.observability.reports import report
from wms_agent.infrastructure.monitoring.repository import history, save
from wms_agent.observability.context import current, stage, answer
from wms_agent.observability.usage import Usage
from wms_agent.integrations.mcp.registry import Executor


def test_chain():
    row = dict(trace="id", path="/api/agent/chat", start=0, ok=True, ms=200,
               input=0, output=0, missing=0, calls=0, tools=[], cost=None)
    token = current.set(row)
    try:
        handler = Usage()
        with stage("intent"):
            handler.on_chat_model_start({}, [], run_id="a", invocation_params={"model":"m"})
        handler.on_llm_end(NS(generations=[[NS(message=NS(usage_metadata=dict(
            input_tokens=11,output_tokens=4)))]]),run_id="a")
        handler.on_llm_error(ValueError("sensitive"),run_id="b")
        answer("FAILED","READ",True)
        attempts = iter([dict(success=False,error={"code":"UPSTREAM_TIMEOUT"}),dict(success=True)])
        async def invoke():
            return next(attempts)
        asyncio.run(Executor("wms_documents", 1).read(invoke))
        result = report([row],1,True,model="m",called=True,success=False)
        assert result["trend"][0]["name"]=="1970-01-01 08:00"
        assert result["calls"]==2 and result["missing"]==1 and result["total"]==15
        assert result["phases"][0]["name"]=="intent"
        assert result["interfaces"][0]["count"]==1
        assert result["mcp"][0]["count"]==2 and result["mcp"][0]["failed"]==1
        assert "sensitive" not in str(result)
        assert report([row],1,True,called=False)["count"]==0
    finally:
        current.reset(token)


def test_scoped_memory_and_paging():
    rows=[dict(scope=("T","W"),trace=str(i),path="/api/agent/chat",start=i,ok=True,ms=0,
               tools=[],models=[],calls=0,cost=None) for i in range(24)]
    assert not asyncio.run(save(None,rows[0]))
    result,source=asyncio.run(history(None,rows,("T","W"),1,23))
    assert source=="memory" and len(result)==22
    assert asyncio.run(history(None,rows,("T","Other"),1,23))[0]==[]
    assert report(result,2,False)["recent"][0]["trace"]=="2"
    assert "scope" not in report(result,1,False)["recent"][0]
