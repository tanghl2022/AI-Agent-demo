from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from wms_agent.identity import principal
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.agent.order_inquiry import classify
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent import semantic, telemetry
from wms_agent.rag import KnowledgeCenter


async def test_scoped_hold_investigation():
    agent=AgentService(N(ainvoke=AsyncMock(return_value={"status":"SUCCESS"})))
    agent.documents=AsyncMock(return_value=dict(success=True,data=dict(warehouse="W",rows=[],summary="已核对",total=0)))
    agent.rag=N(search=AsyncMock(return_value=[dict(source="S",text="必须登记")]),model=AsyncMock())
    token=principal.set(dict(tenant="T",warehouse="W",sub="u",role="operator"))
    async def ask(message,thread="c"):
        ctx=RequestContext(request_id="r",conversation_id=thread,tenant_id="T",warehouse_id="W",user_id="u")
        return await agent.chat(thread,message,request_context=ctx)
    try:
        await ask("查询 MAT002 的库存")
        await ask("为什么预占这么多？")
        agent.documents.assert_awaited_once_with("holds",dict(material="MAT002",state="HELD"))
        assert (await ask("哪些已经超期了？","other"))["status"]=="CLARIFICATION_REQUIRED"
        await ask("哪些已经超期了？")
        agent.documents.assert_awaited_with("holds",dict(material="MAT002",state="OVERDUE"))
        await ask("如果释放这些超期预占，能够满足今天的出库需求吗？")
        agent.documents.assert_awaited_with("holds",dict(material="MAT002",state="SIMULATE"))
        assert "参考资料" in (await ask("按照公司制度可以释放吗？"))["answer"]
        agent.documents.reset_mock()
        result=await ask("MAT002 出库订单为什么库存不足？结合制度")
        assert result["status"]=="SUCCESS"
        assert sorted(c.args[0] for c in agent.documents.await_args_list)==["holds","shipments"]
        await ask("如果释放这些超期预占今天出库缺口如何？")
        agent.documents.assert_awaited_with("holds",dict(material="MAT002",state="SIMULATE"))
        agent.rag.model.ainvoke.assert_not_called()
        assert (await ask("帮我释放 MAT002 的预占"))["status"]=="CLARIFICATION_REQUIRED"
    finally:
        principal.reset(token)


async def test_restricted_classifier():
    model=N(ainvoke=AsyncMock(return_value=N(content="SHIP")))
    assert await classify("MAT002 发不走",model)=="出库订单未完成"
    model.ainvoke.return_value=N(content="release MAT002")
    assert await classify("MAT002 发不走",model) is None


async def test_eval_unique_and_safe_settings(monkeypatch):
    center=KnowledgeCenter(None,None)
    center.call=AsyncMock()
    monkeypatch.setattr(semantic,"active",lambda:True)
    monkeypatch.setattr(semantic,"settings",lambda:dict(embedding=dict(model="e",url="private",apiKey="secret")))
    monkeypatch.setattr(semantic,"search",AsyncMock(return_value=[dict(text="a"),dict(text="b")]))
    assert "secret" not in str(await center.administer("parameters",{}))
    cases=[dict(query="q",expected=i) for i in "abc"]
    result=await center.administer("evaluate",dict(cases=cases))
    assert result["ranks"]==[1,2,0] and result["queries"]==1
    semantic.search.assert_awaited_once()
    with pytest.raises(ValueError):
        await center.administer("evaluate",dict(cases=cases+[{}]))
    semantic.search.assert_awaited_once()


def test_tool_p95():
    row=dict(ms=100,status=200,tools=[dict(name="read",ms=i,ok=i>1) for i in range(1,21)])
    assert telemetry.summary([row])["breakdown"]==[dict(name="read",count=20,failed=1,p95=19)]
