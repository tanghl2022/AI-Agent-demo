"""在授权检索结果内选取岗位证据，相关岗位只用于召回。"""
from .diagnostics import step, evidence

RELATED = {"库管员": "管库岗", "管库岗": "库管员"}
OTHER_ROLES = ("高级柜员", "网点主管")
LIMIT = 3


def target(query):
    roles = [name for name in (*RELATED, *OTHER_ROLES) if name in query]
    return roles[0] if len(roles) == 1 and roles[0] in RELATED else None


def prioritize(query, rows):
    """保持同等级召回的原排序，避免父段中其他岗位的步骤混入。"""
    role = target(query)
    if not role:
        return rows
    ranked = []
    for row in rows:
        body = row.get("context") or row["text"]
        if any(other in body for other in OTHER_ROLES):
            body = row["text"]
            if any(other in body for other in OTHER_ROLES):
                continue
            row = dict(row, context=body)
        priority = 0 if role in body else 1 if RELATED[role] in body else 2
        ranked.append((priority, row))
    return [row for _, row in sorted(ranked, key=lambda item: item[0])]


async def collect(search, question, hybrid):
    """至多补查一次，不把候选岗位当作原岗位，也不扩大知识库范围。"""
    hits = await search(question, kind="answer")
    role = target(question)
    if not role:
        return hits, None
    hits = prioritize(question, hits)

    def direct():
        return [h for h in hits if role in (h.get("context") or h["text"])]

    def candidates():
        return [h for h in hits if RELATED[role] in (h.get("context") or h["text"])]

    if not direct() and (not hits or candidates()):
        async with step("岗位补充检索") as info:
            extra = await search(question.replace(role, RELATED[role]), kind="answer")
            hits = prioritize(question, hits + extra)
            info["detail"] = "候选岗位仅供澄清，未合并岗位职责"
    selected = direct() or candidates() or hits
    unique = {}
    for hit in selected:
        unique.setdefault(hit.get("context") or hit["text"], hit)
    selected = list(unique.values())[:LIMIT]
    evidence(selected, hybrid)
    if not selected or direct():
        return selected, None
    return selected, RELATED[role] if candidates() else ""
