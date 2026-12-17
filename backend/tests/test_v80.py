"""组合变体仅检查路由、作用域和预算，不计作在线泛化准确率。"""
from itertools import product
from unittest.mock import AsyncMock
from types import SimpleNamespace
import pytest
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import rule_intent, create_intent_recognition_node
from wms_agent.apps.warehouse.agent.planning.routing import candidates
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.apps.warehouse.agent.planning.conditional import split

PREFIXES = ["查", "查询", "查一下", "帮我查", "帮我查询"]
CODES = ["MAT001", "MAT002", "MAT003", "MAT-01", "MAT_06"]
VIEWS = ["库存", "库位", "总库存", "可用量", "预占量", "冻结量", "库存流水", "批次库存"]
RISKS = ["跨仓", "所有仓", "昨天", "上周", "下月", "近三天", "审批", "扣减", "移库", "解冻"]


@pytest.mark.parametrize("prefix,code,view", list(product(PREFIXES, CODES, VIEWS)))
async def test_fast_path_no_model(prefix, code, view):
    model = AsyncMock()
    classify = create_intent_recognition_node(SimpleNamespace(with_structured_output=lambda *a, **kw:model))
    result = await classify({"user_message": f"{prefix} {code} {view}"})
    expected = {"库位":"QUERY_LOCATION", "库存流水":"INVENTORY_RECORDS","批次库存":"INVENTORY_RECORDS"}
    assert result["turn_intent"] == expected.get(view,"QUERY_STOCK")
    assert result["turn_material_code"] == code
    model.ainvoke.assert_not_awaited()


@pytest.mark.parametrize("risk,code,join", list(product(RISKS, CODES, ["以及","，顺便看看"])))
def test_no_scope_expansion(risk, code, join):
    text = f"{risk} {code} 库存{join}库位"
    choices, required, notes = candidates(text, ReadAccess(None,None,investigation=True))
    assert notes and not choices and not required


@pytest.mark.parametrize("intro,condition,suffix", list(product(
    ["今天仓库运行怎么样", "今日全仓概览", "本日仓库情况"],
    ["今日缺货","今日盘点差异","超期预占","未完成入库"],
    ["出库订单","入库订单","MAT001 的库存","MAT002 的库位","MAT003 预占明细"])))
def test_predicate_does_not_become_a_task(intro,condition,suffix):
    text = f"{intro}，如果有{condition}，再查{suffix}"
    result = rule_intent(text)
    assert result.targets == [intro,"查"+suffix]
    key = dict(zip(["出库订单","入库订单","MAT001 的库存","MAT002 的库位","MAT003 预占明细"],
                   ["shipments","receipts","stock","locations","holds"]))[suffix]
    branch = split(text, result.targets, ["warehouse",key])
    assert branch["deferred"] == [key] and branch["tasks"] == ["warehouse"]
