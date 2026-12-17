from warehouse_chat import chat
from itertools import product
import pytest
from wms_agent.apps.warehouse.agent.planning.routing import compound, candidates
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import rule_intent


@pytest.mark.parametrize("prefix,join,goal", list(product(
    ["查询","请查","帮我看看","看一下","查"], ["和","以及","，顺便查","同时","、"],
    ["库位","存放位置","放在哪","放哪里"])))
def test_goal_coverage(prefix, join, goal):
    question = f"{prefix} MAT001 库存流水{join}{goal}"
    assert compound(question)
    assert candidates(question, ReadAccess(None,None,investigation=True))[1] == ["locations"]


def test_shortcuts_and_scope():
    assert rule_intent("查询 MAT001 库存流水").intent.value == "INVENTORY_RECORDS"
    assert not compound("/rag MAT001 库存流水和库位")
    assert not candidates("昨天 MAT001 库存流水和库位", ReadAccess(None,None,investigation=True))[0]


async def test_unfamiliar_wording(chat):
    from wms_agent.apps.warehouse.agent.planning.routing import material_pair
    from wms_agent.apps.warehouse.agent.state.agent_intent import IntentResult
    from wms_agent.apps.warehouse.agent.planning import workflow
    from types import SimpleNamespace as N
    from unittest.mock import AsyncMock
    text="MAT001 手头有几件，去哪儿取？"
    result=IntentResult(intent="COMPOUND_READ",material_code="MAT001",confidence=.95,
                        diagnosis_cues=["手头有几件","去哪儿取"])
    assert material_pair(text,result) and not material_pair(text.replace("MAT001","MAT002"),result)
    views=N(stock=AsyncMock(return_value="数量"),locations=AsyncMock(return_value="货位"))
    model=AsyncMock(return_value=dict(tasks=["stock","locations"],analysis=False))
    access=ReadAccess(None,None,investigation=views,planner=model)
    state=await workflow.ainvoke(dict(text=text,material_pair=True),context=access)
    assert state["status"]=="SUCCESS" and "货位" in state["answer"]
    await workflow.ainvoke(dict(text="昨天"+text,material_pair=True),context=access)
    assert model.await_count==1 and views.stock.await_count==1

    ask, agent, classifier = chat
    agent.investigation = views
    views.run = AsyncMock(return_value=None)
    agent.planner = model
    classifier.ainvoke.return_value = result
    reply = await ask(text)
    assert reply["status"] == "SUCCESS" and "货位" in reply["answer"]
    assert views.stock.await_count == views.locations.await_count == 2
