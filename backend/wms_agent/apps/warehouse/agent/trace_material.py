"""Reconcile independent read-only evidence without inferring causality from correlation."""
import asyncio
from .health import health_command
from .investigation import specialist


async def trace_material(code, read, context, scope, rag):
    async def policy():
        if not rag:
            return []
        return await rag.search("缺货复核 库位 盘点 调拨", kind="answer")

    jobs = [
        specialist("库存流水与异常作业", read("wms_trace", code)),
        health_command("经营诊断 " + code, read, context, scope),
        specialist("授权制度", policy())
    ]
    ledger, report, hits = await asyncio.gather(*jobs, return_exceptions=True)
    lines = [f"{code} · 当前仓异常调查"]
    result = {"intent": "MATERIAL_TRACE", "status": "SUCCESS"}
    row = None
    if isinstance(report, dict) and report.get("health"):
        row = report["health"]["rows"][0]
        if row["code"] != code:
            row = None
    steps = []
    matched = False
    if isinstance(ledger, dict) and ledger.get("success") is True and ledger.get("data", {}).get("material") == code:
        data = ledger["data"]
        stock = data["stock"]
        lines.append(f"账面{stock['total']}件，预占{stock['reserved']}件，冻结{stock['frozen']}件，可用{data['available']}件。")
        if stock["reserved"] or stock["frozen"]:
            steps.append("核对预占单和冻结依据，确认可用量口径")
        if data["difference"]:
            steps.insert(0, "先逐箱核对分格差额，记录现场实盘结果")
            lines.append(f"分格记录合计{data['located']}件，差额{data['difference']}件。先核实漏登和移库记录，不能认定实物丢失。")
        else:
            lines.append("分格记录与总账相符，仍需以现场盘点为准。")
        for event in data["entries"][:3]:
            lines.append(f"已过账 {event['kind']} · {event['lot']} · {event['before_total']} → {event['after_total']} 件。")
        if data["issues"]:
            refs = "、".join(f"{a['kind']} {a['order_no']}" for a in data["issues"][:5])
            steps.append("核实单据 " + refs + " 的实际完成情况")
            lines.append(f"同物料待核对单据：{refs}。尚无证据证明这些异常导致缺货。")
        matched = row is not None and row["available"] == data["available"] and not data["difference"]
    else:
        lines.append("未取得对应物料的台账，不能核对可用库存。")
    if matched:
        result.update(health=report["health"], status=report["status"])
        lines.append(report["answer"])
        plan = row.get("plan") or {}
        scenarios = plan.get("scenarios") or {}
        if row["firstDay"]:
            if scenarios.get("expeditedGap"):
                steps.append("即使提前仍短缺，核实其他货源与可调整的需求")
            elif row["orders"]:
                steps.append("向采购复核 " + "、".join(o["orderNo"] for o in row["orders"][:4]) + " 的到货承诺")
            else:
                steps.append("复核未确认在途和七天未预占需求")
        if plan.get("offers"):
            steps.append("复核候选仓安全库存、调拨时效和费用，另行发起审批")
        if row["slowQty"]:
            steps.append("核对长期未动批次及后续需求，评估停采或调剂")
    else:
        result["status"] = "PARTIAL"
        steps.append("补齐台账、批次与当日发布快照后重新核对")
        lines.append("库存、分格或预测证据不齐或不一致，暂不推荐调拨或补货。")
    if isinstance(hits, list) and hits:
        lines.extend(f"制度依据 · {h['source']}：{h['text'][:180]}" for h in hits[:2])
    else:
        lines.append("未取得可引用的授权制度。")
    steps.append("复盘可用量和履约变化，注明影响因素")
    result["steps"] = steps
    lines.append("建议跟进顺序（尚未创建任务）")
    lines.extend(f"{i}. {step}" for i, step in enumerate(steps, 1))
    result["answer"] = "\n".join(lines)
    return result
