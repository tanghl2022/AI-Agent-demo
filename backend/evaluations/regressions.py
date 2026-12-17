"""人工脱敏后入库。重放入口和候选范围，不用预期答案替代模型实际输出。"""
from pathlib import Path
from types import SimpleNamespace
import json
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import rule_intent
from wms_agent.apps.warehouse.agent.planning.routing import candidates
from wms_agent.apps.warehouse.agent.capabilities.catalog import extend_choices
from wms_agent.integrations.mcp.registry import RECORDS


def replay(case):
    text = case["text"]
    intent = rule_intent(text)
    actual = intent.intent.value if intent else "model"
    keys = []
    if actual == "COMPOUND_READ":
        access = SimpleNamespace(investigation=True,documents=True,devices=True,bindings={RECORDS:("records",None)})
        keys, _, notes = candidates(text, access)
        if keys:
            extend_choices(text, access, {"warehouse":"isolated","_session":"test"}, keys, notes)
    missing = sorted(set(case["required"])-set(keys))
    extra = sorted(set(case["forbidden"]).intersection(keys))
    return dict(id=case["id"], actual=actual, candidates=keys, missing=missing, forbidden=extra,
                passed=actual==case["intent"] and not missing and not extra)


def evaluate():
    lines = Path(__file__).with_name("regressions.jsonl").read_text(encoding="utf8").splitlines()
    rows = [replay(json.loads(line)) for line in lines]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("回归集为空或编号重复")
    return rows
