import pytest
from wms_agent.apps.knowledge.splitting import split
from wms_agent.apps.knowledge.rag import prepare, rank


def test_structural_boundaries():
    rows,_=split(["# 入库\n## 到货\n核对箱码\n| 物料 | 批次 |\n| A | B |\n问：如何核对？\n答：扫码","其他页"],{})
    assert [c["kind"] for c in rows]==["正文","正文","表格","问答","正文"]
    assert rows[1]["section"]=="# 入库 / ## 到货"
    assert rows[-1]["page"]==2
    assert rows[-1]["section"]==""


def test_parent_retrieval_excludes_disabled():
    doc=prepare(dict(base="A",title="单据",config=dict(size=80,minimum=10,overlap=0)),["核对物料"+"甲"*76+"不公开"+"乙"*77+"验收"])
    doc["rev"]=1
    for i,c in enumerate(doc["chunks"],1):
        c["seq"]=i
    doc["chunks"].pop(1)
    hit=rank([doc],"核对物料")[0]
    assert "验收" in hit["context"] and "不公开" not in hit["context"]


def test_semantic_fallback_and_limits(monkeypatch):
    monkeypatch.setattr("wms_agent.apps.knowledge.splitting.local_vectors",lambda:None)
    rows,settings=split(["检查入库订单。运输车辆调度。"],dict(mode="semantic",minimum=2,overlap=0))
    assert len(rows)==2 and settings["engine"]=="词项近似"
    for bad in (dict(size=12),dict(overlap=401),dict(mode="missing"),dict(parent=1)):
        with pytest.raises(ValueError):
            split(["正文"],bad)
    with pytest.raises(ValueError):
        split(["正文"]*501,{})


def test_recut_uses_original():
    pages=["甲"*900]
    old=prepare(dict(base="A",title="文档",config={}),pages)
    new=prepare(dict(base="A",title="文档",config=dict(size=300)),old["pages"])
    assert len(old["chunks"])==2 and len(new["chunks"])==4
    assert old["pages"]==pages


async def test_preview_revision_and_changed_options():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from fastapi import HTTPException
    from wms_agent.security.context import principal
    from wms_agent.apps.warehouse.api.knowledge_router import knowledge
    call=AsyncMock()
    service=SimpleNamespace(rag=SimpleNamespace(call=call))
    source=[{"pages":["# 上架\n"+"核对箱格"*100]}]
    async def invoke(action,**args):
        request=SimpleNamespace(json=AsyncMock(return_value={"action":action,"payload":dict(
            base="规程",title="作业",rev=1,**args)}))
        return await knowledge(request,None,service,True)
    marker=principal.set({"permissions":["admin:knowledge"]})
    try:
        call.side_effect=[source,source,source,{"rev":2},[]]
        preview=await invoke("preview",config={})
        with pytest.raises(HTTPException) as changed:
            await invoke("upload",config={"size":200},digest=preview["digest"])
        assert changed.value.status_code==400
        assert await invoke("upload",config={},digest=preview["digest"])=={"rev":2}
        action,data=call.await_args.args
        assert action=="upload" and data["chunks"]==preview["chunks"]
        assert data["pages"]==source[0]["pages"]
        with pytest.raises(HTTPException) as legacy:
            await invoke("preview",config={})
        assert "重新上传" in legacy.value.detail
    finally:
        principal.reset(marker)
