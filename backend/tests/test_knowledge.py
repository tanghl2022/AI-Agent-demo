import asyncio
import json
from types import SimpleNamespace as N
from pathlib import Path
import pytest
from evaluations.retrieval import evaluate
from wms_agent.apps.knowledge.index import Index, pages
from wms_agent.apps.warehouse.agent.investigation import Investigation
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.models.request_context import RequestContext

MANIFEST = Path(__file__).parents[1]/"evaluations/corpus/manifest.json"
SCOPE = ("T001","WH001","reader")


def test_retrieval():
    report = evaluate()
    assert report["recall3"]==1 and report["mrr"]>=.9
    assert all(r["passed"] for r in report["cases"])
    for scope in (("X","WH001","reader"),("T001","X","reader"),("T001","WH001","auditor")):
        assert not Index(MANIFEST).search(scope,"冻结")


def test_revision(tmp_path):
    file = tmp_path/"docs.json"
    base = json.loads(MANIFEST.read_text())[0]
    (tmp_path/"new.txt").write_text("冻结新规",encoding="utf8")
    records = [base,dict(base,revision=2,roles=["operator"],file="new.txt"),dict(base,revision=3,published=False)]
    file.write_text(json.dumps(records))
    index = Index(file)
    assert not index.search(SCOPE,"冻结")
    assert "v2" in index.search(("T001","WH001","operator"),"冻结")[0].citation
    file.write_text(json.dumps([dict(base,file="../secret.txt")]))
    with pytest.raises(ValueError):
        Index(file)


def test_word_pdf(tmp_path):
    from docx import Document
    from pypdf import PdfWriter
    doc = Document()
    doc.add_paragraph("冻结")
    doc.save(tmp_path/"sample.docx")
    assert list(pages(tmp_path/"sample.docx")) == ["冻结"]
    writer = PdfWriter()
    writer.add_blank_page(100,100)
    writer.write(tmp_path/"sample.pdf")
    assert list(pages(tmp_path/"sample.pdf")) == [""]


async def test_investigation():
    ready = asyncio.Event()
    class Stock:
        async def query_stock(self,code):
            await asyncio.wait_for(ready.wait(),1)
            return N(material_code=code,total_qty=10,available_qty=6,reserved_qty=3,frozen_qty=1)
        async def query_locations(self,code):
            ready.set()
            raise TimeoutError()
    svc = AgentService(None)
    svc.investigation = Investigation(Index(MANIFEST),Stock())
    async def chat(message,user="u"):
        ctx = RequestContext(user_id=user,tenant_id="T001",warehouse_id="WH001",request_id="r",conversation_id="c")
        return await svc.chat("c",message,request_context=ctx)
    await chat("/memory 简洁")
    assert (await chat("/kb 冻结"))["answer"].count("原文摘录")==1
    assert (await chat("/kb 冻结","v"))["answer"].count("原文摘录")==2
    await chat("/memory 清除")
    assert (await chat("/kb 冻结"))["answer"].count("原文摘录")==2
    result = await chat("综合调查 MAT001 冻结")
    assert result["status"]=="PARTIAL" and "可用 6" in result["answer"] and "库位未取得" in result["answer"]
    assert (await chat("/kb 薪资"))["status"]=="FAILED"
    assert (await svc.chat("c","/kb 冻结"))["status"]=="FAILED"
