from unittest.mock import AsyncMock
from datetime import date
import pytest
from wms_agent.apps.warehouse.agent.documents import analyze
from wms_agent.application import app


@pytest.mark.parametrize("question,kind,expected",[
    ("今天有哪些入库订单没有完成？为什么？","receipts",{"from":str(date.today()),"to":str(date.today()),"state":"UNFINISHED"}),
    ("哪些出库订单因为库存不足无法执行？","shipments",{"state":"SHORT"}),
    ("MAT002 的 80 件预占库存分别被哪些订单占用？","holds",{"state":"HELD","material":"MAT002"}),
    ("这批库存从什么时候入库，经过哪些库位？","batches",{"asc":True,"material":"MAT002"}),
    ("批次 B-MAT002 什么时候入库？","batches",{"asc":True,"lot":"B-MAT002"}),
    ("哪些调拨单已撤销？","transferlog",{"state":"CANCELLED"}),
    ("已释放的预占明细","holds",{"state":"RELEASED"}),
    ("调拨单为什么还没有执行完成？","transferlog",{"state":"OUTSTANDING"}),
    ("哪些盘点差异可能是出入库操作导致的？","counts",{})
])
async def test_document_intents(question,kind,expected):
    read=AsyncMock(return_value={"success":True,"data":dict(warehouse="W",rows=[],summary="",total=0)})
    answer,_=await analyze(question,read,"W","MAT002")
    read.assert_awaited_once_with(kind,expected)
    assert "未查到" in answer["answer"]


async def test_reject_commands_and_missing_context():
    read=AsyncMock()
    for text in ["帮我释放 MAT002 的预占","帮我冻结 MAT002","批准调拨单 12","这批什么时候入库","查询 WH002 的入库订单"]:
        answer,_=await analyze(text,read,"WH001")
        assert answer["status"]=="CLARIFICATION_REQUIRED"
    read.assert_not_awaited()
    paths=app.openapi()["paths"]
    assert not any("/workflow/freeze" in p or "/agent/workbench" in p for p in paths)
