"""按租户、仓库和时间读写运行库；不可用时回退到当前进程。"""
import asyncio

from psycopg.types.json import Jsonb

from wms_agent.observability.context import LIMIT, instant

def is_ai(row):
    return (row.get("path", "").startswith("/api/agent/chat") or row["calls"] or
            any(t["name"] != "wms_knowledge" for t in row["tools"]))


async def save(pool, row):
    if not pool:
        return False
    try:
        async with asyncio.timeout(1), pool.connection() as conn:
            await conn.execute(
                """INSERT INTO public.agent_activity (trace, tenant, warehouse, started_at, payload)
                   VALUES (%s,%s,%s,%s,%s)""",
                (row["trace"], *row["scope"], instant(row["start"]),
                 Jsonb({k:v for k,v in row.items() if k != "scope"})))
        return True
    except Exception:
        return False  # telemetry must never break chat


async def history(pool, memory, scope, start, end):
    local = [r for r in memory if r.get("scope") == scope and start <= r["start"] < end and is_ai(r)]
    try:
        async with asyncio.timeout(4), pool.connection() as conn:
            cursor = await conn.execute(
                """SELECT payload FROM public.agent_activity
                   WHERE tenant=%s AND warehouse=%s AND started_at >= %s AND started_at < %s
                   ORDER BY started_at DESC LIMIT %s""", (*scope, instant(start), instant(end), LIMIT+1))
            rows = {r["trace"]:r async for (r,) in cursor}
        pending = [r for r in local if r["trace"] not in rows and not r.get("saved")]
        rows.update((r["trace"], r) for r in pending)
        return list(rows.values()), "mixed" if pending else "postgres"
    except Exception:
        return local, "memory"
