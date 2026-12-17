"""Select read-only specialists from the requested analyses. Never plan writes."""
import asyncio
from datetime import date
import re
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
from .health import health_command
from .investigation import specialist

LABELS = {"inbound":"入库","outbound":"出库","purchase":"采购","counting":"盘点"}
TOPIC = re.compile("综合运营诊断|作业分析|运营分析|入库分析|出库分析|采购分析|盘点分析|盘点差异|采购延期|出入库分析")


class Metric(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    kind: Literal["inbound","outbound","purchase","counting"]
    lines: int = Field(gt=0)
    pending: int = Field(ge=0)
    late: int = Field(ge=0)
    differences: int = Field(ge=0)
    expected: int = Field(ge=0)
    actual: int = Field(ge=0)


async def activity(read, scope):
    raw = await read("wms_activity", scope[1])
    data = raw["data"]
    if raw["success"] is not True or (data["tenant"],data["warehouse"]) != scope or data["day"] != str(date.today()):
        raise ValueError
    rows = [Metric.model_validate(row) for row in data["rows"]]
    if len({r.kind for r in rows}) != len(rows) or not rows:
        raise ValueError
    if any(max(r.late, r.pending+r.differences)>r.lines for r in rows):
        raise ValueError
    return {r.kind:r for r in rows}


async def operations_command(message, read, context, scope):
    if not TOPIC.search(message):
        return await health_command(message, read, context, scope)
    failed = dict(intent="OPERATIONS",status="FAILED",answer="当前仓作业明细不可用，请核对权限和同步状态。")
    from wms_agent.security.context import principal
    who = principal.get()
    if (not context or not read or (context.tenant_id,context.warehouse_id) != scope
            or (who and (who["tenant"],who["warehouse"]) != scope)):
        return failed
    if scope[1] == "WH001" or scope == ("lab", "demo"):
        message = re.sub(r"(?<![零一二三四五六七八九十0-9])(?:一|1)号仓", "", message)
    text = re.sub(r"(?:近|最近)\s*(?:30|三十)\s*天|未来\s*(?:7|七)\s*天|跨仓调拨|仓储运营|ABC分类", "", message, flags=re.I)
    if re.search("仓|提交|执行|调整|移库|冻结|审批|下单|上月|本月|[a-zA-Z0-9]|上周|本周|昨日|昨天|[一二三四五六七八九十]+天",text):
        return dict(failed,status="CLARIFICATION_REQUIRED",answer="作业分析仅支持当前仓近30天汇总，请单独提交其他请求。")
    diagnostic = "综合运营诊断" in message
    query = message.replace("仓储运营","运营").replace("综合运营诊断","库存健康综合运营诊断")
    tasks = [specialist("运营作业",activity(read,scope))]
    if diagnostic or re.search("库存健康|呆滞|缺货预测|跨仓调拨|安全库存|ABC分类|库存成本|库存周转|库龄",message,re.I):
        tasks.append(specialist("库存风险",health_command(query,read,context,scope)))
    results = await asyncio.gather(*tasks, return_exceptions=True)
    stock = results[1] if len(results)>1 and isinstance(results[1],dict) else {}
    if not isinstance(results[0],dict):
        if "health" not in stock:
            return failed
        return dict(stock,status="PARTIAL",answer=stock["answer"]+"\n"+failed["answer"])
    metrics = results[0]
    wanted = [k for k,v in LABELS.items() if v in message]
    if "出入库" in message:
        wanted = list(dict.fromkeys(["inbound","outbound",*wanted]))
    if not wanted or "作业分析" in message or "运营分析" in message:
        wanted = list(LABELS)
    lines = [f"{scope[1]} · 近30天作业分析（按单据物料行）"]
    selected = []
    for kind in wanted:
        if kind not in metrics:
            lines.append(f"{LABELS[kind]}未提供数据。")
            continue
        row = metrics[kind]
        selected.append(row.model_dump())
        lines.append(f"{LABELS[kind]} {row.lines}行，未完成 {row.pending}，超期 {row.late}，已完成数量不符 {row.differences}。")
    if len(results)>1:
        lines.append(stock.get("answer","库存风险不可用。"))
    if diagnostic:
        actions = []
        for row in selected:
            label = LABELS[row["kind"]]
            if row["late"]:
                actions.append(f"{label}有{row['late']}行超期，先核对未完成单据及承诺日期。")
            if row["differences"]:
                actions.append(f"{label}有{row['differences']}行数量差异，复核原始单据与实收实发记录。")
        if actions:
            lines.insert(1, "建议核查\n" + "\n".join(actions))
        if stock.get("health") and any(r["firstDay"] for r in stock["health"]["rows"]):
            lines.append("在途到货和作业延期需按订单逐项核对，汇总数据无法确认特定物料的缺货原因。")
    complete = len(selected)==len(wanted) and (len(tasks)==1 or stock.get("status")=="SUCCESS")
    return dict(stock,intent="OPERATIONS",status="SUCCESS" if complete else "PARTIAL" if selected or stock.get("health") else "FAILED",
                activity=selected,answer="\n".join(lines))
