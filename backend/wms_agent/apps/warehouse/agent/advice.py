"""Explicit one-turn commands never mutate pending workflow state."""
import asyncio
import re
from pydantic import BaseModel, Field


class Sop(BaseModel, strict=True):
    topic: str
    revision: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)


class Supply(BaseModel, strict=True):
    materialCode: str
    planDate: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    availableQty: int = Field(ge=0)
    dailyQty: int = Field(ge=0)
    safetyQty: int = Field(ge=0)
    leadDays: int = Field(ge=1, le=365)
    incoming7d: int = Field(ge=0)
    suggestedQty: int = Field(ge=0)
    peakGap: int = Field(ge=0)


def parse_advice(message: str) -> str:
    text = message.strip().rstrip("。？！?!")
    patterns = (
        (r"(?:请|帮我)?(?:查询|查看|查一下)?\s*([A-Za-z0-9_-]{1,64})\s*(?:的)?(?:未来)?(?:七|7)天(?:需要补多少货|补货建议|需要补货多少)", "/replenish"),
        (r"(?:请|帮我)?(?:查询|查看|查一下)?\s*([A-Za-z0-9_-]{1,64})\s*(?:的)?补货建议(?:及|和)制度", "/review"),
        (r"(?:请|帮我)?(?:查询|查看|查一下)\s*(?:制度|规程|SOP)\s*([A-Za-z0-9_-]{1,64})", "/sop"),
        (r"(?:请|帮我)?(?:查询|查看|查一下)\s*([A-Za-z0-9_-]{1,64})\s*的(?:操作规程|制度|SOP)", "/sop"),
    )
    for pattern, command in patterns:
        match = re.fullmatch(pattern, text)
        if match:
            return f"{command} {match[1]}"
    return message


async def advice_command(message, read, context, scope):
    message = parse_advice(message)
    command, *args = message.split()
    if command not in {"/sop", "/replenish", "/review"}:
        return None
    supply = command in {"/replenish", "/review"}
    result = {"intent": "REPLENISHMENT" if supply else "SOP_QUERY", "status": "FAILED"}
    if supply and (not context or not context.warehouse_id or
                   (context.tenant_id, context.warehouse_id) != scope):
        return {**result, "answer": "请先确认已认证的租户与仓库范围。"}
    if len(args) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args[0]):
        return {**result, "status": "CLARIFICATION_REQUIRED",
                "answer": "请提供物料编码，如 /replenish MAT001" if supply else "请提供一个主题编码，如 /sop FREEZE"}
    code = args[0]
    if read is None:
        return {**result, "answer": "未启用只读建议工具。"}
    if command == "/review":
        plan, sop = await asyncio.gather(
            advice_command(f"/replenish {code}", read, context, scope),
            advice_command("/sop SUPPLY", read, context, scope),
        )
        count = sum(item["status"] == "SUCCESS" for item in (plan, sop))
        return {"intent": "SUPPLY_REVIEW", "status": ("FAILED", "PARTIAL", "SUCCESS")[count],
                "answer": f"补货测算｜{plan['answer']}\n\n复核制度｜{sop['answer']}"}
    try:
        raw = await read("wms_replenishment" if supply else "wms_sop", code)
        if raw.get("success") is not True:
            if raw.get("error") == "NOT_FOUND":
                return {**result, "answer": "未找到当日补货计划。" if supply else "未找到已发布制度。"}
            raise ValueError()
        if supply:
            plan = Supply.model_validate(raw["data"])
            if plan.materialCode != code:
                raise ValueError()
            warning = "请优先核查加急到货或调拨可行性。" if plan.peakGap else ""
            return {**result, "status": "SUCCESS", "answer": (
                f"[WMS {plan.planDate}] {code} 可用 {plan.availableQty}，日耗 {plan.dailyQty}，"
                f"安全库存 {plan.safetyQty}，七日内在途 {plan.incoming7d}。"
                f"七日建议补货 {plan.suggestedQty}，交期 {plan.leadDays} 天，"
                f"到货前最大缺口 {plan.peakGap}。{warning}仅供复核，未下单。")}
        doc = Sop.model_validate(raw["data"])
        if doc.topic != code:
            raise ValueError()
        answer = f"《{doc.title}》[SOP {code} v{doc.revision}]\n{doc.content}"
        return {**result, "status": "SUCCESS", "answer": answer}
    except Exception:
        return {**result, "answer": "查询失败或返回数据不匹配，请稍后核实。"}
