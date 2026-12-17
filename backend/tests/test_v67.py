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
