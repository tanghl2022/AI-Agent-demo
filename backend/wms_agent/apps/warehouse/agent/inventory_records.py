"""Interpret explicit evidence requests and present authorized Java rows."""
import re

from ..models.records import TOPICS, MATERIAL_PATTERN, MAX_PAGE

_TOPIC = "|".join(TOPICS)
_CODE = MATERIAL_PATTERN
_QUERY = re.compile(
    rf"(?:请)?(?:帮我)?(?:查一下|查询|查看|看看|查)?\s*(?:物料)?\s*"
    rf"(?:(?P<material>{_CODE})\s*的?\s*(?P<topic>{_TOPIC})|(?P<first>{_TOPIC})\s*(?P<code>{_CODE}))"
    r"(?:明细)?(?:有哪些)?\s*(?:第\s*(?P<page>[0-9]{1,6})\s*页)?[？?。！!]*")


def parse_records(text):
    match = _QUERY.fullmatch(text.strip())
    if match:
        return (TOPICS[match["topic"] or match["first"]], match["material"] or match["code"],
                int(match["page"] or 1))


async def answer_records(text, read, warehouse):
    request = parse_records(text)
    if not request or not 1 <= request[2] <= MAX_PAGE:
        return dict(status="CLARIFICATION_REQUIRED", answer="请指定当前仓一个物料及有效页码，例如“查询 MAT001 库存流水第2页”。")
    kind, material, page = request
    failed = dict(status="FAILED", answer="库存记录暂不可用，无法判断有无记录。")
    try:
        reply = await read(*request)
        if reply.get("status") == 403:
            return dict(status="FAILED", answer="当前账号没有对应库存视图权限。")
        data = reply["data"]
        if reply["success"] is not True or (data["warehouse"], data["kind"], data["material"], data["page"]) != (warehouse, *request):
            return failed
        title = next(label for label, code in TOPICS.items() if code == kind)
        lines = [f"{warehouse} · {material} · {title} · 第{page}页"]
        if kind == "freezes":
            lines.append("仅列出有权查看的冻结申请，不能据此推算当前冻结余额。")
        if not data["rows"]:
            lines.append("本页未查到授权记录。")
        for row in data["rows"]:
            lines.append(" · ".join(f"{k} {v if v is not None else '未提供'}" for k, v in row.items()))
        if data["more"]:
            lines.append(f"还有更多记录，可查询“{material} {title}第{page+1}页”。")
        return dict(status="SUCCESS", answer="\n".join(lines))
    except (KeyError, TypeError, AttributeError, TimeoutError):
        return failed
