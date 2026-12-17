from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent.apps.knowledge.rag import KnowledgeCenter
from wms_agent.apps.knowledge.local_retrieval import LocalVectors


CTX = RequestContext(request_id="r", conversation_id="c", tenant_id="t", warehouse_id="W", user_id="u")


@pytest.mark.parametrize("question", ["二号仓作业分析", "上月作业分析", "执行采购分析并下单", "入库分析 MAT004"])
async def test_unsupported_scope_never_runs_tools(question):
    read = AsyncMock()
    result = await AgentService(None, read, ("t","W")).chat("c",question,request_context=CTX)
    assert result["status"] == "CLARIFICATION_REQUIRED"
    read.assert_not_awaited()


@pytest.mark.parametrize("failure", ["wrong_scope","impossible","duplicate","ok"])
async def test_metrics_validate_before_explaining(failure):
    row = dict(kind="counting",lines=2,pending=1,late=1,differences=2 if failure=="impossible" else 1,
               expected=5,actual=4)
    data = dict(tenant="other" if failure=="wrong_scope" else "t",warehouse="W",day=str(date.today()),
                rows=[row,row] if failure=="duplicate" else [row])
    read = AsyncMock(return_value=dict(success=True,data=data))
    result = await AgentService(None,read,("t","W")).chat("c","盘点分析",request_context=CTX)
    read.assert_awaited_once_with("wms_activity","W")
    if failure=="ok":
        assert result["status"]=="SUCCESS" and result["activity"]==[row]
        partial = await AgentService(None,read,("t","W")).chat("c","作业分析和库存健康",request_context=CTX)
        assert partial["status"]=="PARTIAL" and "health" not in partial
    else:
        assert result["status"]=="FAILED" and not result.get("activity")


async def test_configured_policy_cannot_redirect_provider(monkeypatch):
    monkeypatch.setenv("WMS_RAG_MODELS","backup")
    invocation = AsyncMock(return_value=SimpleNamespace(content="复核[1]"))
    model = SimpleNamespace(model_name="main",bind=Mock(return_value=SimpleNamespace(ainvoke=invocation)))
    center = KnowledgeCenter(object(),model)
    center.search = AsyncMock(return_value=[dict(source="手册",text="复核")])
    center.call = AsyncMock(side_effect=[[dict(model="other",guidance="x")],[dict(model="backup",guidance="简要")]])
    assert "已停用" in await center.answer("盘点")
    model.bind.assert_not_called()
    assert "复核[1]" in await center.answer("盘点")
    model.bind.assert_called_once_with(model="backup")
    assert "简要" in invocation.call_args.args[0][0][1]


def test_persisted_embedding_is_reused_and_dimensions_checked():
    encoder=Mock()
    encoder.encode.return_value=[[1.0,0.0]]
    encoder.get_sentence_embedding_dimension.return_value=2
    saved=LocalVectors(encoder).encode_document([dict(text="盘点")])
    encoder.encode.reset_mock()
    doc=SimpleNamespace(text="盘点")
    assert LocalVectors(encoder).search([doc],"盘库",[],saved)==[doc]
    encoder.encode.assert_called_once_with(["盘库"],normalize_embeddings=True)
    encoder.get_sentence_embedding_dimension.return_value=3
    with pytest.raises(ValueError):
        LocalVectors(encoder).search([doc],"盘库",[],saved)


def test_preflight_checks_independent_keys_without_leaking_values():
    from wms_agent.config import Settings, McpSettings
    from wms_agent.preflight import issues
    secret = "private"*6
    result = issues(Settings(jwt_key=secret,mcp=McpSettings(token=secret),llm_api_key=secret))
    assert any("复用" in text for text in result)
    assert secret not in str(result)


@pytest.mark.parametrize("gap", [0,3])
async def test_diagnosis_requests_transfers_only_when_needed(gap):
    calls = []
    async def read(tool, code):
        calls.append(tool)
        rows = {
            "wms_activity": [dict(kind=k,lines=1,pending=0,late=1,differences=0,expected=2,actual=2)
                             for k in ("inbound","outbound","counting","purchase")],
            "wms_aging": [dict(code="M",oldestDays=1,slowValue=0,slowQty=0,turnover=None)],
            "wms_shortage": [dict(code="M",available=0,demand30=10,firstDay=1 if gap else 0,
                                  peakGap=gap,priority="P1" if gap else "OK",orders=[])],
            "wms_decisions": [dict(code="M",value=0,gap=gap,remaining=gap,offers=[])]
        }
        return dict(success=True,data=dict(tenant="t",warehouse=code,day=str(date.today()),version="1",
                                           unavailable=[],rows=rows[tool]))
    report = await AgentService(None,read,("t","W")).chat("c","近30天综合运营诊断",request_context=CTX)
    assert report["status"] == "SUCCESS" and "建议核查" in report["answer"]
    assert ("wms_decisions" in calls) == bool(gap)
