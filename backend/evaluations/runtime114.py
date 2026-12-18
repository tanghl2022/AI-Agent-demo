"""本地复合图耗时回归。单并发隔离读取器，不连接模型、MCP 或业务库。"""
import asyncio
import json
from statistics import median, quantiles
from time import perf_counter
from types import SimpleNamespace
from wms_agent.apps.warehouse.agent.planning import workflow
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS
from wms_agent.apps.warehouse.agent.capabilities.catalog import describe
from wms_agent.apps.warehouse.agent.capabilities.search import search
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.security.context import principal


async def evaluate(repetitions=100):
    text = "今天 MAT001 的出库订单缺货，为什么？"
    first, elapsed = [], []
    calls = failures = 0

    async def read(kind,filters):
        nonlocal calls
        calls += 1
        first.append(perf_counter()-start)
        return dict(success=True,data=dict(warehouse="isolated",total=1,summary="",
                    rows=[dict(doc="test",material="MAT001",state="SHORT",planned=1,actual=0,lot="",evidence="")]))

    async def plan(schema,prompt,question):
        return schema(tasks=["stock" if "stop" in prompt else "shipments"],analysis=True)

    async def stock(code):
        nonlocal calls
        calls += 1
        return "inventory"

    access = ReadAccess(read,None,investigation=SimpleNamespace(stock=stock),planner=plan)
    token = principal.set(dict(tenant="test",warehouse="isolated"))
    try:
        for _ in range(repetitions):
            start = perf_counter()
            result = await workflow.ainvoke({"text":text},context=access)
            elapsed.append(perf_counter()-start)
            failures += int(result.get("supplemental") != ["stock"] or result["status"]!="SUCCESS")
    finally:
        principal.reset(token)

    def timing(sample):
        return {"p50_ms":round(median(sample)*1000,3),
                "p95_ms":round(quantiles(sample,n=100,method="inclusive")[94]*1000,3)}

    return dict(samples=repetitions,concurrency=1,failures=failures,reads=calls,
                first_reader=timing(first),graph=timing(elapsed),
                full_chars=len(str(describe(LABELS))),selected_chars=len(str(describe(search(text,LABELS)))))


if __name__ == "__main__":
    report = asyncio.run(evaluate())
    print(json.dumps(report))
    raise SystemExit(int(bool(report["failures"] or report["reads"]!=2*report["samples"])))
