"""V105～V114 只读能力与运行时回归。"""
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.capabilities.descriptor import DIRECTORY
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS, Plan


def test_v105():
    assert DIRECTORY.keys() == LABELS.keys()
    assert all(d.description and d.provider for d in DIRECTORY.values())


from wms_agent.apps.warehouse.agent.capabilities.search import search


def test_v106():
    assert next(iter(search("客户催货，发货明细", LABELS))) == "shipments"
    assert search("发货", {"stock":"物料库存"}) == {"stock":"物料库存"}
    assert not search("查全部", {})


def test_v107():
    from wms_agent.config import PLANNING
    labels = {**LABELS, **{f"k{i}":"其他" for i in range(100)}}
    result = search("公司要求怎么办",labels,["k98","k99"])
    assert len(result) == PLANNING.search_limit
    assert list(result)[:3] == ["k98","k99","knowledge"]
    assert result == search("公司要求怎么办",labels,["k98","k99"])


async def test_v108(chat):
    from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
    from wms_agent.apps.knowledge.rag import KnowledgeCenter
    ask,agent,model = chat
    agent.rag = KnowledgeCenter(None,None)
    agent.rag.search = AsyncMock(return_value=[])
    model.ainvoke.return_value = IntentResult(intent="KNOWLEDGE",confidence=.98,
        targets=["货还没发走","公司要求怎么办"],capabilities=["shipments","knowledge"],unfinished=["shipments"])
    reply = await ask("今天哪些货还没发走，公司要求怎么办？")
    assert "已核对" in reply["answer"]
    assert agent.documents.await_args.args[1]["state"] == "UNFINISHED"
    assert "演练设备" not in str(model.ainvoke.await_args.args[0][0][1].split("唯一能力键")[-1])
    agent.rag.search.assert_awaited_once()


def test_v109():
    from wms_agent.apps.warehouse.agent.state.observation import Observation
    row = dict(status="SUCCESS",answer="secret",policy_scope=dict(matched=False,states=["secret"]))
    empty = Observation.from_result("shipments",row)
    assert empty.matched is False and empty.evidence and "secret" not in str(empty.summary())
    denied = Observation.from_result("shipments",dict(row,status="FAILED"))
    assert denied.matched is None and not denied.evidence


@pytest.mark.parametrize("decision",["stock","stop","write","shipments"])
async def test_v110(chat,decision):
    from types import SimpleNamespace as N
    ask,agent,_ = chat
    agent.investigation = N(stock=AsyncMock(return_value="本仓库存"))
    agent.planner = AsyncMock(side_effect=[Plan(tasks=["shipments"],analysis=True),
                                            Plan(tasks=[decision],analysis=False)])
    agent.documents.return_value["data"].update(total=1,rows=[dict(
        doc="OUT-TEST",material="MAT001",lot="",state="SHORT",planned=2,actual=0,evidence="敏感明细")])
    answer = await ask("今天 MAT001 的出库订单缺货，为什么？")
    assert agent.documents.await_count == 1
    assert agent.planner.await_count == 2
    assert "敏感明细" not in str(agent.planner.await_args)
    assert ("本仓库存" in answer["answer"]) == (decision=="stock")
    assert agent.investigation.stock.await_count == int(decision=="stock")


def test_v111():
    from wms_agent.apps.warehouse.agent.planning.budget import remaining, pending
    from wms_agent.config import PLANNING
    assert remaining(dict(deadline=0)) == 0
    assert pending(dict(results={"holds":{"status":"FAILED"}},tasks=["holds","stock","stock"])) == ["stock"]
    with pytest.raises(ValueError):
        pending(dict(tasks=list(range(PLANNING.max_tasks+1))))


@pytest.mark.parametrize("prefix",["/rag ","查知识库:","知识库问答：","知识库 "])
async def test_v112(chat,prefix):
    ask,agent,model = chat
    await ask(prefix+"今天有哪些出库订单，按规定如何处理？")
    agent.documents.assert_not_awaited()
    agent.rag.answer.assert_awaited_once()
    model.ainvoke.assert_not_awaited()


def test_v113():
    from wms_agent.observability.context import current,execution_summary
    token = current.set(dict(calls=1,tools=[],input=1,output=1,missing=0))
    try:
        search("客户名称不应进入记录",LABELS)
        current.get()["_selection"].update(chosen=["今日出库订单"],added=[],stop="结束")
        result = execution_summary()["execution"]["selection"]
        assert "客户名称" not in str(result)
        assert result["eligible"] == len(LABELS) and "_selection" not in current.get()
    finally:
        current.reset(token)


async def test_v114(chat):
    ask,agent,model = chat
    agent.planner = AsyncMock(return_value=Plan(tasks=["shipments"],analysis=True))
    result = await ask("今天 MAT001 的出库订单缺货，为什么？")
    assert "未查到" in result["answer"]
    agent.planner.assert_awaited_once()
    model.ainvoke.assert_not_awaited()
    agent.documents.assert_awaited_once()
