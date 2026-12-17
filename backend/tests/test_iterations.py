from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent.apps.knowledge.rag import KnowledgeCenter
from wms_agent.apps.knowledge.local_retrieval import LocalVectors


@pytest.mark.parametrize('bad', ['', 'gap', 'version', 'self', 'invalid', 'missing', 'curve'])
async def test_joint_plan_rejects_unreconciled_suggestions(bad):
    async def read(tool, code):
        row = {
            'wms_aging': dict(oldestDays=90, slowValue=0, slowQty=0, turnover=None),
            'wms_shortage': dict(available=0, demand30=30, firstDay=1, peakGap=7, priority='P1', orders=[]),
            'wms_decisions': dict(value=0, gap=7, remaining=4 if bad=='gap' else 3,
                                  offers=[dict(quantity=4, warehouse='W' if bad=='self' else 'B')])
        }[tool]
        if tool == 'wms_decisions' and bad != 'missing':
            row['scenarios'] = dict(demand7=7, noOrdersGap=7, expeditedGap=7,
                                    delayedGap=6 if bad=='invalid' else 7, delayedTransferGap=3)
        if tool == 'wms_decisions' and bad == 'curve':
            row['delayCurve'] = [dict(gap=7, transferGap=2)] * 7
        stamp = 'old' if bad=='version' and tool=='wms_decisions' else 'v1'
        return dict(success=True, data=dict(day=str(date.today()), version=stamp, tenant='T', warehouse=code,
                                            unavailable=[], rows=[dict(code='M', **row)]))
    service = AgentService(None, read, ('T','W'))
    ctx = RequestContext(request_id='r', conversation_id='c', tenant_id='T', warehouse_id='W', user_id='u')
    result = await service.chat('c', '经营诊断', request_context=ctx)
    assert ('延期仍缺3件' in result['answer']) == (not bad)
    assert result['status'] == ('PARTIAL' if bad else 'SUCCESS')
    assert ('调剂候选' in result['answer']) == (not bad)
    if not bad:
        service.rag = SimpleNamespace(search=AsyncMock(return_value=[{"source": "调拨规程", "text": "复核"}]))
        combined = await service.chat("c", "跨仓调拨建议并结合制度", request_context=ctx)
        assert "调拨规程" in combined["answer"] and "调剂候选" in combined["answer"]
        assert "调剂候选" in (await service.chat('c', '它怎么补货', request_context=ctx))["answer"]
        other = ctx.model_copy(update={"user_id": "other"})
        assert (await service.chat("c", "它怎么补货", request_context=other))["status"] == "CLARIFICATION_REQUIRED"
    assert (await service.chat('c', '执行跨仓调拨', request_context=ctx))['status']=='CLARIFICATION_REQUIRED'


async def test_auth_failure_returns_evidence():
    error = RuntimeError()
    error.status_code = 401
    center = KnowledgeCenter(None, SimpleNamespace(ainvoke=AsyncMock(side_effect=error)))
    center.search = AsyncMock(return_value=[dict(source="手册", text="双人复核")])
    result = await center.answer("盘点")
    assert "鉴权失败" in result and "双人复核" in result


def test_local_vectors_never_return_cached_revoked_documents():
    class Vector:
        def __init__(self, hit):
            self.hit = hit

        def __matmul__(self, other):
            return int(self.hit == other.hit)

    class Encoder:
        def encode(self, texts, **kwargs):
            return [Vector(t in {'盘库','盘点'}) for t in texts]
    index = LocalVectors(Encoder())
    doc = SimpleNamespace(text='盘点')
    assert index.search([doc], '盘库', []) == [doc]
    assert index.search([SimpleNamespace(text='出库')], '盘库', []) == []


def test_diagnosis_first_worse_delay_and_transfer_limit():
    from wms_agent.apps.warehouse.agent.health import diagnosis, Plan, Aging, Risk

    plan = Plan(code="M", value=1, gap=3, remaining=0, offers=[dict(warehouse="B", quantity=3)],
                scenarios=dict(demand7=10, noOrdersGap=9, expeditedGap=0, delayedGap=5, delayedTransferGap=2),
                delayCurve=[dict(gap=n, transferGap=n-3) for n in [3, 5, 6, 8, 9, 9, 9]])
    risk = Risk(code="M", available=1, demand30=42, firstDay=1, peakGap=3, priority="P1",
                orders=[dict(orderNo="PO1", day=2, quantity=10, confirmed=True)])
    age = Aging(code="M", oldestDays=10, slowValue=0, slowQty=0, turnover=1)
    answer = "".join(diagnosis(plan, risk, age))
    assert "延后2天" in answer and "PO1" in answer and "届时仍缺2件" in answer
    plan.delayCurve = None
    assert "延期临界点" not in "".join(diagnosis(plan, risk, age))
