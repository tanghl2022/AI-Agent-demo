from datetime import date
import pytest
from warehouse_chat import chat
from wms_agent.security.context import principal
from wms_agent.apps.warehouse.agent.planning.handover import targets


@pytest.mark.parametrize("case", ["both","empty","inbound","forbidden","partial","invalid","page"])
async def test_handover(chat, case):
    ask, agent, model = chat
    token = principal.set({**principal.get(), "permissions":[] if case=="forbidden" else ["inventory:read"]})
    calls = []
    async def read(kind, filters):
        calls.append(kind)
        assert filters == {"from":str(date.today()), "to":str(date.today()), "state":"UNFINISHED"}
        if case=="partial" and kind=="shipments":
            return dict(success=False,status=403)
        row = dict(doc="DOC1",material="MAT001",lot="",state="OPEN",planned=2,actual=1,evidence="授权记录")
        rows = [] if case=="empty" else [row]
        return dict(success=True,data=dict(day=str(date.today()),warehouse="wrong" if case=="invalid" else "W",
            total=21 if case=="page" else len(rows),rows=rows, summary=""))
    agent.documents.side_effect = read
    try:
        reply = await ask("今天入库交接清单" if case=="inbound" else "今日交接核对")
    finally:
        principal.reset(token)
    model.ainvoke.assert_not_awaited()
    if case=="forbidden":
        assert not calls
        return
    assert sorted(calls)==(["receipts"] if case=="inbound" else ["receipts","shipments"])
    assert "缺少交接凭证" in reply["answer"]
    assert reply["status"]=={"partial":"PARTIAL","invalid":"FAILED"}.get(case,"SUCCESS")
    if case=="empty":
        assert "未查到未结单据" in reply["answer"]
    if case=="partial":
        assert "1/2" in reply["answer"] and "DOC1" in reply["answer"]
    if case=="page":
        assert "明细未完整展示" in reply["answer"]


@pytest.mark.parametrize("message", ["确认今天出库交接","昨天交接核对","所有仓今日交接核对","今日交接核对并执行移库"])
def test_no_overreach(message):
    assert not targets(message)
