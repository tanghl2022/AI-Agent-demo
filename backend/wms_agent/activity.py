"""Warehouse-scoped technical history. No prompts or business payloads."""
import asyncio
from collections import defaultdict
from math import ceil
from datetime import datetime, timezone
from psycopg.types.json import Jsonb

from .telemetry import totals

LIMIT = 10000


def instant(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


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


def stats(rows):
    times = sorted(r["ms"] for r in rows)
    return dict(count=len(rows), avg=round(sum(times)/len(times)) if times else None,
                failed=sum(not r.get("ok", True) for r in rows),
                **{f"p{n}":times[ceil(n*len(times)/100)-1] if times else None for n in (50,95,99)})


def report(rows, page, hourly, **filters):
    from datetime import timedelta
    zone = timezone(timedelta(hours=8))
    groups = {key:defaultdict(list) for key in ("interfaces","models","phases","mcp","trend")}
    items = []
    for row in sorted(rows, key=lambda r:r["start"], reverse=True)[:LIMIT]:
        if any(str(value).casefold() not in str(row.get(k,"")).casefold()
               for k,value in filters.items() if value and k in ("trace","user","path","intent")):
            continue
        if filters.get("called") is not None and bool(row["calls"]) != filters["called"]:
            continue
        if filters.get("success") is not None and row["ok"] != filters["success"]:
            continue
        models = row.get("models", [])
        if filters.get("model") and not any(m["name"] == filters["model"] for m in models):
            continue
        items.append(row)
        groups["interfaces"][row["path"]].append(row)
        bucket = instant(row["start"]).astimezone(zone).strftime("%Y-%m-%d %H:00" if hourly else "%Y-%m-%d")
        groups["trend"][bucket].append(row)
        for m in models:
            groups["models"][m["name"]].append(m)
            groups["phases"][m["phase"]].append(m)
        for t in row["tools"]:
            if t.get("server"):
                groups["mcp"][t["server"]+" / "+t["name"]].append(t)
    priced = [r for r in items if r["calls"] and r["cost"] is not None]
    return dict(**stats(items), **totals(items), truncated=len(rows)>LIMIT,
                cost=sum(r["cost"] for r in priced) if priced else None,
                unpriced=sum(bool(r["calls"]) and r["cost"] is None for r in items),
                recent=[{k:v for k,v in r.items() if k not in ("scope","saved","stages")}
                        for r in items[(page-1)*20:page*20]],
                **{key:[dict(name=name, **stats(batch), **totals(batch))
                        for name,batch in sorted(group.items())] for key,group in groups.items()})
