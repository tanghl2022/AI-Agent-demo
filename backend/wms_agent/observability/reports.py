"""独立于 HTTP 和数据库的调用统计。"""
from collections import defaultdict
from datetime import timedelta, timezone
from math import ceil

from .context import instant, LIMIT


def totals(rows):
    counts = {key: sum(r.get(key, 0) for r in rows) for key in ("calls","input","output","missing")}
    # 未上报缓存明细时不推定为零。混合版本按覆盖调用数显示。
    coverage = sum(r.get("cacheCalls",0) for r in rows)
    if coverage:
        counts.update(cacheCalls=coverage, cached=sum(r.get("cached",0) for r in rows))
    return dict(counts, total=counts["input"] + counts["output"])


def summary(rows):
    items = list(rows)
    times = sorted(r["ms"] for r in items)
    tools = {}
    for row in items:
        for tool in row["tools"]:
            tools.setdefault(tool["name"], []).append(tool)
    breakdown = []
    for name, calls in tools.items():
        durations = sorted(call["ms"] for call in calls)
        breakdown.append(dict(name=name, count=len(calls), failed=sum(not c["ok"] for c in calls),
                              p95=durations[ceil(len(calls)*.95)-1]))
    stages = {}
    for row in items:
        for name, usage in row.get("stages", {}).items():
            stages.setdefault(name, []).append(usage)
    return dict(tokens=totals(items), stages={name: totals(group) for name, group in stages.items()},
                breakdown=sorted(breakdown,key=lambda item:-item["p95"]), failed_tools=sum(not t["ok"] for r in items for t in r["tools"]),
                count=len(items), p95_ms=times[ceil(len(times)*.95)-1] if times else None,
                errors=sum(r["status"] >= 400 for r in items), recent=items[-30:])


def stats(rows):
    times = sorted(r["ms"] for r in rows)
    return dict(count=len(rows), avg=round(sum(times)/len(times)) if times else None,
                failed=sum(not r.get("ok", True) for r in rows),
                **{f"p{n}":times[ceil(n*len(times)/100)-1] if times else None for n in (50,95,99)})


def report(rows, page, hourly, **filters):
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
