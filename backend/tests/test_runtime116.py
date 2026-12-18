"""V116 本地能力检索回归，完整目录用于测试排序，不代表用户权限。"""
import pytest

from wms_agent.apps.warehouse.agent.capabilities.catalog import describe
from wms_agent.apps.warehouse.agent.capabilities.search import search
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS


@pytest.mark.parametrize("question,expected", [
    ("今天仓里忙不忙？", "warehouse"),
    ("MAT001 现在还有多少能用？", "stock"),
    ("MAT001 搁在哪个货架上？", "locations"),
    ("今天的货还没收完的有哪些？", "receipts"),
    ("客户在催，今天哪些单还没发走？", "shipments"),
    ("MAT001 这批货被谁占着了？", "holds"),
    ("演练的机器都在线吗？", "devices"),
    ("演练中哪些机器在报错？", "alarms"),
    ("演练里这台机器还在跑吗？", "device"),
    ("这种情况按公司规定该找谁签字？", "knowledge"),
])
def test_colloquial_first_choice(question, expected):
    assert next(iter(search(question, LABELS))) == expected


def test_distinct_goals_and_permission_boundary():
    text = "MAT001 被谁占着？按公司规定该找谁签字？"
    assert set(list(search(text, LABELS))[:2]) == {"holds", "knowledge"}
    assert next(iter(search(text, LABELS, ["stock"]))) == "stock"
    limited = {"stock": LABELS["stock"], "external": "历史流水"}
    assert search(text, limited, ["holds"]) == limited
    assert next(iter(search("历史流水", limited))) == "external"


def test_no_partial_alias_or_prompt_expansion():
    assert next(iter(search("机器", LABELS))) == next(iter(LABELS))
    assert "被谁占着" not in str(describe(search("被谁占着", LABELS)))


def test_order_occupancy_does_not_hide_explicit_order_goal():
    question = "MAT001 是被哪张单占了？"
    assert next(iter(search(question, LABELS))) == "holds"
    assert next(iter(search(question, LABELS, ["shipments"]))) == "shipments"
