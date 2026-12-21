import pytest
from warehouse_chat import chat
from wms_agent.apps.warehouse.agent.documents import HANDOVER_REQUEST


@pytest.mark.parametrize("mode", ["ok", "empty", "offline", "denied", "other", "wrong", "error"])
async def test_handover_record(chat, mode):
    ask, agent, model = chat
    rows = [] if mode == "empty" else [dict(doc="AA" if mode == "wrong" else "A", material="M",
        state="inbound", evidence="交接记录 H1 · 接收方未登记")]
    status = {"offline": 503, "denied": 403, "error": 500}.get(mode, 200)
    agent.documents.return_value = dict(success=status == 200, status=status, data=dict(
        warehouse="X" if mode == "other" else "W", rows=rows, total=len(rows), summary="登记不证明签收"))
    result = await ask("查询单号 A 的交接凭证")
    agent.documents.assert_awaited_once_with("handovers", {"doc": "A"})
    model.ainvoke.assert_not_awaited()
    assert ("H1" in result["answer"]) == (mode == "ok")
    assert result["status"] == ("SUCCESS" if mode in ("ok", "empty") else "FAILED")
    if mode == "offline":
        assert "尚未就绪" in result["answer"]
    if mode == "empty":
        assert "未查到" in result["answer"]


def test_read_scope():
    assert not HANDOVER_REQUEST.fullmatch("跨仓查询订单 A 的交接记录")
    assert not HANDOVER_REQUEST.fullmatch("查询订单 A 的交接记录并签收")
