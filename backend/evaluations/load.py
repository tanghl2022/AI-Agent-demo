"""离线验证真实 LangGraph 调度，模型及业务读取器均隔离，绝不加载服务凭据。"""
import asyncio
import json
from time import perf_counter
from types import SimpleNamespace
from wms_agent.apps.warehouse.agent.planning import workflow
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.observability.reports import stats
from wms_agent.security.context import principal


async def exercise(concurrency, failure=False, count=100):
    gate = asyncio.Semaphore(concurrency)
    calls = 0

    async def planner(*_):
        return dict(tasks=["stock","locations","stock"],analysis=False)

    async def read(code, kind):
        nonlocal calls
        calls += 1
        await asyncio.sleep(.003)
        if failure and kind=="stock":
            raise TimeoutError
        return f"{kind}/{principal.get()['warehouse']}/{code}"

    access=ReadAccess(None,None,planner=planner,investigation=SimpleNamespace(
        stock=lambda c:read(c,"stock"), locations=lambda c:read(c,"locations")))

    async def run(i):
        async with gate:
            started=perf_counter()
            code=f"MAT{i:04d}"
            warehouse=f"W{i}"
            token=principal.set(dict(warehouse=warehouse))
            try:
                result=await workflow.ainvoke({"text":f"查询 {code} 库存，同时查询库位"},context=access)
                expected="PARTIAL" if failure else "SUCCESS"
                ok=(result["status"]==expected and f"locations/{warehouse}/{code}" in result["answer"]
                    and result["tasks"]==["stock","locations"] and not result["fallback"])
                return dict(ms=round((perf_counter()-started)*1000),ok=ok)
            finally:
                principal.reset(token)

    start=perf_counter()
    rows=await asyncio.gather(*(run(i) for i in range(count)))
    return dict(concurrency=concurrency, injected_timeout=failure, reads=calls,
                qps=round(count/(perf_counter()-start),1), **stats(rows))


async def main():
    results=[await exercise(n,f) for f in (False,True) for n in (1,5,10,20)]
    print(json.dumps(results,indent=2))
    return int(any(r["failed"] or r["reads"]!=r["count"]*2 for r in results))


if __name__=="__main__":
    raise SystemExit(asyncio.run(main()))
