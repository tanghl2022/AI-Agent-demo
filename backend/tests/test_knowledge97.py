"""来自现场问句的隔离评测，校验岗位污染、检索预算与引用范围。"""
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from wms_agent.apps.knowledge.rag import KnowledgeCenter
from wms_agent.apps.knowledge.answer import parse, Status
from wms_agent.apps.knowledge.diagnostics import RetrievalTrace, active_trace
from wms_agent.apps.knowledge.specialist import prioritize


@pytest.mark.parametrize("question", ["库管员操作流程", "库管员操作规则"])
async def test_role(question):
    trace = RetrievalTrace(AsyncMock())
    token = active_trace.set(trace)
    center = KnowledgeCenter(None, N(ainvoke=AsyncMock()))
    unrelated = dict(source="网点",text="高级柜员登录现金入库界面，由网点主管授权")
    candidate = dict(source="调拨",text="管库岗提取调拨实物，机构内现金交接")
    center.search = AsyncMock(side_effect=[[unrelated], [candidate]])
    try:
        result = await center.answer(question)
        assert "管库岗" in result and "高级柜员" not in result
        assert trace.answer["status"] == "NEED_CLARIFICATION"
        assert center.search.await_count == 2 and trace.sources[0]["cited"]
        center.model.ainvoke.assert_not_awaited()
    finally:
        active_trace.reset(token)


def test_parent():
    mixed = dict(text="库管员清点",context="库管员清点，网点主管授权")
    assert prioritize("库管员操作流程",[dict(text="管库岗"), mixed])[0]["context"] == mixed["text"]
    assert prioritize("库管员和高级柜员的区别",[mixed]) == [mixed]


def test_refs():
    assert parse('{"status":"ANSWERED","body":"清点[1]"}', 1) == (Status.ANSWERED,"清点[1]",{1})
    with pytest.raises(ValueError):
        parse('{"status":"ANSWERED","body":"清点[2]"}', 1)
    assert parse('{"status":"NO_EVIDENCE","body":"无依据"}', 1)[2] == set()
