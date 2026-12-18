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
