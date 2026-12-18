"""V105～V114 只读能力与运行时回归。"""
from unittest.mock import AsyncMock
import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.capabilities.descriptor import DIRECTORY
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS, Plan


def test_v105():
    assert DIRECTORY.keys() == LABELS.keys()
    assert all(d.description and d.provider for d in DIRECTORY.values())
