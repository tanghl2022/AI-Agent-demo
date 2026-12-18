"""Live model, fixed questions and isolated service responses. Never calls WMS or VCS."""
import asyncio
import json
from datetime import date
from pathlib import Path
from time import monotonic
from types import SimpleNamespace as N

from langchain_openai import ChatOpenAI
from wms_agent.config import load_settings
from wms_agent.security.context import principal
from wms_agent.integrations.mcp.registry import RECORDS
from wms_agent.apps.warehouse.models.records import RECORDS_BINDING
from wms_agent.observability.usage import Usage
from wms_agent.observability.context import current
from wms_agent.observability.reports import totals
from wms_agent.apps.warehouse.agent.planning import create_planner, workflow
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess


async def run():
    settings = load_settings()
    model = ChatOpenAI(model=settings.llm_model, api_key=settings.llm_api_key,
        base_url=settings.llm_base_url, callbacks=[Usage()], timeout=7, max_retries=0)
    from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import create_intent_recognition_node
    classify = create_intent_recognition_node(model)
    planner = create_planner(model)
    reads = []
    semantic = {
        "今天哪些货没发走，哪些还没收进来？": {"shipments","receipts"},
        "今天哪些货没发走，哪些还没收进来，MAT001 还能用多少？": {"shipments","receipts","stock"},
        "今天仓库运行怎么样，如果有今日缺货，再查未完成的出库订单": {"warehouse"},
    }
    report = []
    async def documents(kind, filters):
        reads.append((kind, filters.get("state")))
        return dict(success=True,data=dict(warehouse="TEST",day=str(date.today()),rows=[],total=0,summary=""))
    async def devices(tool, args):
        return dict(success=True,data=dict(simulation=True,warehouse="VCS-DEMO",devices=[
            dict(id="ST01",type="STACKER",state="OFFLINE",collectedAt="2025-01-01T00:00:00Z")]))
    async def stock(code):
        return "隔离库存证据"
    async def records(kind, material, page):
        return dict(success=True, data=dict(warehouse="TEST",kind=kind,material=material,page=page,rows=[],more=False))
    access = ReadAccess(documents,None,devices=devices,investigation=N(stock=stock,locations=stock),
                        planner=planner,bindings={RECORDS: (RECORDS_BINDING,records)})
    token = principal.set(dict(tenant="test", _session="isolated", warehouse="TEST", permissions=["inventory:read"]))
    try:
        for text, expected, tasks in [
            ("今天仓库整体运行情况怎么样？顺便帮我判断一下设备故障有没有影响出库效率。",2,None),
            ("查询 MAT001 库存，顺便看看 ST01 的状态",1,{"stock","device"}),
            ("查 MAT001 库存流水，同时查库位",1,{RECORDS,"locations"}),
            *((text, 1, goals) for text, goals in semantic.items()),
        ]:
            reads.clear()
            row = dict(input=0,output=0,calls=0,missing=0,tools=[])
            mark = current.set(row)
            start = monotonic()
            try:
                state = {"text":text}
                if text in semantic:
                    intent = await classify(dict(user_message=text))
                    state["targets"] = intent["turn_targets"]
                    state["draft"] = intent["turn_draft"]
                result = await workflow.ainvoke(state,context=access)
                ok = (not result["fallback"] and row["calls"]==expected and not row["missing"]
                      and (("仓库运行概览" in result["answer"] and "无法判断" in result["answer"]
                            and result["status"]=="PARTIAL" and "reasoning" in row.get("stages",{}))
                           if expected==2 else set(result["tasks"])==tasks and result["status"]=="SUCCESS"))
                if text in semantic:
                    conditional = tasks == {"warehouse"}
                    ok = (bool(state["targets"]) and row["calls"] == expected and not row["missing"]
                          and set(result["tasks"]) == tasks and not result["fallback"]
                          and ((result["status"]=="PARTIAL" and len(reads)==7 and "未补查" in result["answer"])
                               if conditional else (result["status"]=="SUCCESS" and sorted(reads)==
                               [("receipts","UNFINISHED"),("shipments","UNFINISHED")])))
                report.append(dict(reads=reads.copy(),tasks=result["tasks"],status=result["status"],passed=ok,
                                   ms=round((monotonic()-start)*1000),tokens=totals([row]),
                                   stages=row.get("stages",{}),timings=row["tools"]))
            finally:
                current.reset(mark)
    finally:
        principal.reset(token)
    print(json.dumps(report))
    Path(__file__).with_name("planning-live.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    if not all(r["passed"] for r in report):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(run())
