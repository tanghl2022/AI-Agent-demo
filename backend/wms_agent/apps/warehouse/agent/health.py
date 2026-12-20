"""单仓只读联合分析，业务指标和优先级全部来自 Java。"""
import asyncio
import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field
from wms_agent.security.context import principal
from .investigation import specialist

Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Count = Annotated[int, Field(ge=0)]
Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Aging(BaseModel, strict=True):
    code: Code
    oldestDays: Count
    slowValue: Amount
    slowQty: Count
    turnover: Amount | None


class Order(BaseModel, strict=True):
    orderNo: Code
    day: int = Field(ge=1, le=7)
    quantity: int = Field(gt=0)
    confirmed: Literal[True]


class Offer(BaseModel, strict=True):
    warehouse: Code
    quantity: int = Field(gt=0)


class Scenarios(BaseModel, strict=True):
    demand7: Count
    noOrdersGap: Count
    expeditedGap: Count
    delayedGap: Count
    delayedTransferGap: Count


class Delay(BaseModel, strict=True):
    gap: Count
    transferGap: Count


class Plan(BaseModel, strict=True):
    code: Code
    value: float = Field(ge=0, allow_inf_nan=False)
    gap: Count
    offers: list[Offer]
    remaining: Count
    cost30: Amount | None = None
    category: Literal["A","B","C","N"] | None = None
    safety: Count | None = None
    safetyGap: Count | None = None
    scenarios: Scenarios | None = None
    delayCurve: list[Delay] | None = Field(default=None, min_length=7, max_length=7)


class Risk(BaseModel, strict=True):
    code: Code
    available: Count
    demand30: Count
    firstDay: int = Field(ge=0, le=7)
    peakGap: Count
    priority: Literal["P1", "P2", "P3", "OK"]
    orders: list[Order]


def unpack(raw, scope, model):
    data = raw["data"]
    if (raw["success"] is not True or (data["tenant"], data["warehouse"]) != scope
            or data["day"] != date.today().isoformat() or not isinstance(data["version"], str)
            or not data["version"].strip() or not data["rows"]):
        raise ValueError()
    rows = [model.model_validate(row) for row in data["rows"]]
    if len({r.code for r in rows}) != len(rows):
        raise ValueError()
    return data["version"], rows


ACTIONS = {
    "P1": "立即核实加急或调拨",
    "P2": "提前复核补货计划",
    "P3": "复核停采、调剂或消化计划",
    "OK": "继续观察",
}


def diagnosis(plan, risk, age):
    s = plan.scenarios
    lines = []
    if risk.firstDay or s.delayedGap:
        if not risk.firstDay:
            action = "按期可覆盖，但依赖到货。请采购跟踪交期并准备备用货源"
        elif not risk.orders:
            action = "七天内无确认到货。先核实未确认订单，再安排调剂或补采"
        elif s.expeditedGap:
            action = f"供给总量不足。即使全部提前仍缺{s.expeditedGap}件，优先落实额外货源"
        else:
            action = f"供需时点错配。请采购优先争取第{risk.firstDay}天用料前到货，无法提前再评估调拨"
        lines.append(f"{risk.priority} {risk.code} 可用{risk.available}件，七天需求向上取整{s.demand7}件。{action}。")
        lines.append(f"峰值缺口 • 按期{plan.gap}件，全部提前{s.expeditedGap}件，延期两天{s.delayedGap}件，无到货{s.noOrdersGap}件。")
        if plan.offers:
            lines.append(f"按建议调拨后，按期仍缺{plan.remaining}件，延期仍缺{s.delayedTransferGap}件。先比较运费与催交费，避免重复补货。")
    if plan.delayCurve:
        trigger = next(((n, d) for n, d in enumerate(plan.delayCurve, 1) if d.gap > plan.gap), None)
        if trigger:
            days, scenario = trigger
            orders = "、".join(o.orderNo for o in sorted(risk.orders, key=lambda o: o.day))
            lines.append(f"{risk.code} 延期临界点：确认在途统一延后{days}天时，峰值缺口首次从"
                         f"{plan.gap}件扩大到{scenario.gap}件。优先核实{orders or '在途清单'}的到货承诺。")
            if plan.offers and not plan.remaining and scenario.transferGap:
                lines.append(f"原调拨方案只能覆盖按期缺口，届时仍缺{scenario.transferGap}件，需同步准备备用货源。")
        elif plan.gap and s.noOrdersGap == plan.gap:
            lines.append(f"{risk.code} 七天内即使没有到货，峰值缺口也不扩大。请先核实"
                         + ("能否提前到首次缺货前。" if s.expeditedGap < plan.gap else "新增供给或需求调整。"))
    if age.slowQty:
        check = "仍有需求，先核对预占和可用批次" if risk.demand30 else "核实后续订单和替代料，再评估停采或调剂"
        lines.append(f"{age.code} 最长库龄{age.oldestDays}天且近30天无出库，占用{age.slowValue:,.2f}元。{check}。")
    return lines


class SnapshotIssue(ValueError):
    """只有两路读取返回相同的受控原因，才能据此解释失败。"""


def snapshot_failure(results):
    generic = "库存或在途快照缺失、过期或不一致，无法判断风险。"
    first, second = results
    if not (isinstance(first, SnapshotIssue) and isinstance(second, SnapshotIssue) and first.args == second.args):
        return generic
    code, last = first.args
    reasons = {
        "HEALTH_MISSING": "本仓未查到今日或历史健康批次，请核对数据发布。",
        "HEALTH_HISTORY": "近 30 天物料日数据不完整，请核对每日明细。",
        "HEALTH_LOTS": "批次数量与库存总账不一致，请核对批次明细。",
        "HEALTH_MANIFEST": "健康批次发布清单与明细不一致，请核对物料及在途订单。",
    }
    if code == "HEALTH_STALE" and isinstance(last, str):
        try:
            day = date.fromisoformat(last)
        except ValueError:
            return generic
        if day < date.today():
            return f"本仓今日健康批次尚未发布，最近历史批次日期为 {day}。请核对今日数据发布，无法用历史批次判断今日风险。"
    if isinstance(code, str) and code in reasons:
        return reasons[code] + "当前无法判断风险。"
    return generic


async def health_command(message, read, context, scope):
    explain = bool(re.search("经营诊断|缺货原因|呆滞原因|缺货归因|为什么.*(?:缺货|呆滞)|到货推迟|方案对比", message))
    decision = explain or bool(re.search("跨仓调拨建议|跨仓调剂|跨仓调拨分析|智能补货|跨仓调拨|ABC分类|安全库存|库存成本", message, re.I))
    if not decision and not re.search("库存健康|呆滞|库龄|库存周转|缺货预测|库存预警|可能缺货", message):
        return None
    failed = {"intent": "INVENTORY_HEALTH", "status": "FAILED"}
    who = principal.get()
    actual = (who["tenant"], who["warehouse"]) if who else None
    if context:
        if who and actual != (context.tenant_id, context.warehouse_id):
            return {**failed, "answer": "会话身份不一致。"}
        actual = context.tenant_id, context.warehouse_id
    if not read or not actual or not all(actual) or actual != scope:
        return {**failed, "answer": "请先认证并确认仓库权限。"}
    _, warehouse = actual
    alias = warehouse == "WH001" or actual == ("lab", "demo")
    label = "一号仓" if alias else warehouse
    # Keep adjacent material codes separate. Remove only the supported time windows.
    text = re.sub(r"(?:近|最近)\s*(?:30|三十)\s*天|未来\s*(?:7|七)\s*天", " ", message)
    explicit = re.fullmatch(r"查询物料\s+([A-Za-z0-9_-]{1,64})\s+的库存健康", text.strip())
    if explicit:
        text = ""
    if alias:
        text = re.sub(r"(?<![零一二三四五六七八九十0-9])(?:一|1)号仓", "", text)
    text = re.sub(r"(?<![A-Za-z0-9_-])" + re.escape(warehouse) + r"(?![A-Za-z0-9_-])", "", text)
    if explain:
        text = re.sub("到货推迟(?:两|二|2)天", "", text)
        if re.search("到货推迟.{0,5}天", text):
            return {**failed, "status": "CLARIFICATION_REQUIRED", "answer": "当前仅支持到货推迟两天的情景。"}
    if decision:
        text = re.sub("ABC分类", "", text, flags=re.I)
        text = re.sub("跨仓调拨建议|跨仓调剂|跨仓调拨分析|跨仓调拨", "", text)
        if re.search("执行|确认|提交|创建|发起|下发|审批", text):
            return {**failed, "status": "CLARIFICATION_REQUIRED", "answer": "当前仅提供跨仓调拨测算，不执行调拨。"}
    if ("仓" in text or re.search(r"WH\d+|(?:近|未来)\s*[一二三四五六七八九十百0-9]+\s*天|个月|上月", text, re.I)
            or re.search("冻结|下单|移库|扣减|调整库存", text)):
        return {**failed, "status": "CLARIFICATION_REQUIRED",
                "answer": f"仅支持{label}全仓近30天分析和未来7天预测，请单独提交只读查询。"}
    codes = [explicit[1]] if explicit else re.findall(r"[A-Za-z0-9_-]+", text)
    if len(codes) > 1 or (codes and len(codes[0]) > 64):
        return {**failed, "status": "CLARIFICATION_REQUIRED", "answer": "请一次指定一个物料编码。"}
    async def evidence(tool, model):
        data = await read(tool, warehouse)
        if data.get("success") is False:
            raise SnapshotIssue(data.get("error"), data.get("lastDay"))
        stamp, items = unpack(data, actual, model)
        return stamp, items, data["data"].get("unavailable")

    try:
        results = await asyncio.gather(
            specialist("库龄与周转", evidence("wms_aging", Aging)),
            specialist("需求与确认在途", evidence("wms_shortage", Risk)), return_exceptions=True)
        for result in results:
            if isinstance(result, asyncio.CancelledError):
                raise result
        if any(isinstance(result, Exception) for result in results):
            return {**failed, "answer": snapshot_failure(results)}
        (version, ages, _), (other, risks, _) = results
        by_code = {r.code: r for r in risks}
        if version != other or {a.code for a in ages} != by_code.keys():
            raise ValueError()
    except Exception:
        return {**failed, "answer": "库存或在途快照缺失、过期或不一致，无法判断风险。"}
    plans = {}
    unavailable = []
    plan_failed = False
    if "综合运营诊断" in message and any(r.firstDay for r in risks):
        decision = True
    if decision:
        try:
            stamp, items, unavailable = await specialist("调拨与到货推演", evidence("wms_decisions", Plan))
            if stamp != version or {p.code for p in items} != by_code.keys():
                raise ValueError()
            for p in items:
                s = p.scenarios
                if (explain and not s) or (s and not (
                        s.expeditedGap <= p.gap <= s.delayedGap <= s.noOrdersGap <= s.demand7
                        and s.delayedTransferGap == s.delayedGap - (p.gap - p.remaining))):
                    raise ValueError()
                if p.delayCurve:
                    gaps = [p.gap] + [d.gap for d in p.delayCurve]
                    if (not s or gaps != sorted(gaps) or gaps[2] != s.delayedGap or gaps[-1] != s.noOrdersGap
                            or any(d.gap - d.transferGap != p.gap - p.remaining for d in p.delayCurve)):
                        raise ValueError()
                if (p.gap != by_code[p.code].peakGap or sum(x.quantity for x in p.offers)+p.remaining != p.gap
                        or len({x.warehouse for x in p.offers}) != len(p.offers)
                        or any(x.warehouse == warehouse for x in p.offers)):
                    raise ValueError()
            if not isinstance(unavailable, list) or not all(isinstance(x, str) for x in unavailable):
                raise ValueError()
            plans = {p.code: p for p in items}
        except Exception:
            plan_failed = True
            unavailable = []
    if codes:
        code = codes[0]
        if code not in by_code:
            return {**failed, "answer": f"当前快照未找到物料 {code}，请核对编码。"}
        ages = [a for a in ages if a.code == code]
        risks = [by_code[code]]
    slow = [a for a in ages if a.slowQty]
    rows = [{**a.model_dump(), **by_code[a.code].model_dump(),
             "action": ACTIONS[by_code[a.code].priority]} for a in ages]
    lines = [f"{label} · {date.today()} · 近30天 · {len(rows)}种物料，{len(slow)}种呆滞"]
    if explain and plans and len(risks) > 1:
        urgent = [r for r in risks if r.firstDay]
        if urgent:
            first = min(urgent, key=lambda r: (r.firstDay, r.code))
            lines.append(f"优先核实 {first.code}，第{first.firstDay}天最早出现缺口；同日物料还需结合订单优先级。")
        for title, group in (
            ("全部提前仍需额外货源", [r.code for r in urgent if plans[r.code].scenarios.expeditedGap]),
            ("提前到货可覆盖缺口", [r.code for r in urgent if not plans[r.code].scenarios.expeditedGap]),
            ("按期可覆盖但依赖交期", [r.code for r in risks if not r.firstDay and plans[r.code].scenarios.noOrdersGap]),
        ):
            if group:
                lines.append(title + "：" + "、".join(group[:8]) + ("等" if len(group)>8 else ""))
    if explain and plans:
        lines.append("情景假设：七天内确认订单全部提前至首日用料前，或统一延后两天。仅推演，不代表供应商违约。")
        age_index = {a.code: a for a in ages}
        risks.sort(key=lambda r: (r.priority == "OK", r.priority, r.firstDay))
        for r in risks:
            lines.extend(diagnosis(plans[r.code], r, age_index[r.code]))
        lines.append("资金占用不等于损失，缺少运费、加急费和停工成本，无法判断最低成本方案。")
    if slow:
        lines.append("呆滞资金占用排名（元） " + "、".join(f"{a.code} {a.slowValue:,.2f}" for a in slow[:5]))
    else:
        lines.append("未发现满90天且近30天无出库的呆滞批次。")
    lines.append("未来7天按近30天日均未预占需求预测，确认在途日末入账。")
    if not any(r.firstDay for r in risks):
        lines.append("预计未来7天无缺货。")
    for r in risks:
        if r.priority == "OK":
            continue
        summary = f"{r.priority} {r.code}"
        if r.firstDay:
            orders = "、".join(f"{o.orderNo} 第{o.day}天到{o.quantity}" for o in r.orders)
            action = ACTIONS[r.priority]
            summary += (f" 可用{r.available}，第{r.firstDay}天首次缺货，峰值缺口{r.peakGap}，"
                        f"在途 {orders or '七天内无确认到货'}。{action}。")
        else:
            summary += f" {ACTIONS[r.priority]}。"
        lines.append(summary)
    if codes:
        risk = risks[0]
        lines.append(f"{risk.code} 可用{risk.available}件，近30天未预占需求{risk.demand30}件。")
        if not risk.firstDay and risk.orders:
            lines.append("确认在途 " + "、".join(
                f"{o.orderNo} 第{o.day}天到{o.quantity}" for o in risk.orders))
    if plan_failed:
        lines.append("调剂数据不可用或版本不一致，仅展示当前仓风险。")
    if plans:
        lines.append("调拨仅供核对，假设在首次缺货前到仓，需复核批次可用量和运输时效。")
        if unavailable:
            lines.append("未纳入测算的仓库：" + "、".join(unavailable))
        for row in rows:
            plan = plans[row["code"]]
            row["plan"] = plan.model_dump()
            if explain:
                row["diagnosis"] = diagnosis(plan, by_code[plan.code], age_index[plan.code])
            if plan.category and re.search("ABC分类|安全库存|库存成本", message, re.I):
                floor = "未配置" if plan.safety is None else f"{plan.safety}件，低于安全线 {plan.safetyGap}件"
                category = "无成本基数" if plan.category == "N" else plan.category
                lines.append(f"{plan.code} {category} 类，库存金额 {plan.value:.2f} 元，安全库存{floor}。")
            if plan.gap:
                offers = "、".join(f"{o.warehouse}仓 {o.quantity}件" for o in plan.offers)
                lines.append(f"{plan.code} 调剂候选 {offers or '无'}，剩余需补 {plan.remaining}件。")
    for a in ages:
        rate = "无日均库存金额，不可计算" if a.turnover is None else f"{a.turnover:.4f}次"
        lines.append(f"{a.code} 最长库龄{a.oldestDays}天，呆滞{a.slowQty}件，周转{rate}")
    return {"intent": "INVENTORY_HEALTH", "status": "PARTIAL" if plan_failed or unavailable else "SUCCESS", "answer": "\n".join(lines),
            "health": {"unavailable": unavailable, "planFailed": plan_failed, "warehouse": label, "version": version, "day": date.today().isoformat(), "rows": rows}}
