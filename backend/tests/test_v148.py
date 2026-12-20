from datetime import date

import pytest
from warehouse_chat import chat
from wms_agent.security.context import principal
from wms_agent.apps.warehouse.agent.planning.handover import targets


@pytest.mark.parametrize("direction,kind", [("入库", "receipts"), ("出库", "shipments")])
async def test_linked_job_evidence(chat, direction, kind):
    ask, agent, model = chat
    evidence = "关联仓内作业 2 笔，最近创建 JOB-2 已过账"
    row = dict(doc="DOC1", material="MAT001", lot="", state="OPEN", planned=3, actual=2, evidence=evidence)
    agent.documents.return_value = dict(success=True, data=dict(day=str(date.today()), warehouse="W",
        total=1, rows=[row], summary=""))
    token = principal.set({**principal.get(), "permissions": ["inventory:read"]})
    try:
        reply = await ask(f"今天{direction}交接前核对单据和关联作业")
    finally:
        principal.reset(token)
    assert agent.documents.await_args.args[0] == kind
    assert evidence in reply["answer"] and "缺少交接凭证" in reply["answer"]
    model.ainvoke.assert_not_awaited()


def test_job_lookup_scope():
    assert not targets("今天跨仓交接关联作业")
    assert not targets("今天交接前核对关联作业并确认签收")
