"""Offline answer evaluation. Compare displayed facts with independent labelled fields."""
import json
import re
from pathlib import Path

from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import rule_intent
from wms_agent.apps.warehouse.agent.nodes.agent.context_merge import merge_agent_context
from wms_agent.apps.warehouse.agent.nodes.query.query_stock import create_query_stock_node
from wms_agent.apps.warehouse.models.query import StockQueryResult

LABELS = {"总库存": "total_qty", "冻结": "frozen_qty", "预占": "reserved_qty", "可用库存": "available_qty"}
DATA = {"MAT001": (130, 20, 10, 100), "A-02": (100, 80, 15, 5), "ZERO": (0, 0, 0, 0)}


def score(answer, expected, stock):
    prefix = f"物料 {stock.material_code}："
    valid = answer.startswith(prefix) and answer.endswith("。")
    shown = []
    for part in answer[len(prefix):-1].split("，"):
        match = re.fullmatch(r"(\S+) (\d+)", part)
        if not match or match[1] not in LABELS:
            valid = False
            continue
        key = LABELS[match[1]]
        valid = valid and int(match[2]) == getattr(stock, key)
        shown.append(key)
    matched = len(set(expected) & set(shown))
    precision = matched / len(shown) if shown else 0
    recall = matched / len(expected)
    return dict(precision=precision, recall=recall, f1=2*matched/(len(expected)+len(shown)),
                grounded=valid and bool(shown), passed=valid and shown == expected, shown=shown)


async def evaluate_answers():
    rows = []
    for line in Path(__file__).with_name("answer.jsonl").read_text(encoding="utf8").splitlines():
        case = json.loads(line)
        text = case["text"]
        code = next(m for m in DATA if m in text)
        stock = StockQueryResult(code, *DATA[code])
        intent = rule_intent(text)
        answer = ""
        if intent and intent.intent.value == "QUERY_STOCK" and intent.material_code == code:
            state = merge_agent_context(dict(user_message=text, turn_intent=intent.intent.value,
                turn_material_code=code, turn_query_focus=[f.value for f in intent.query_focus]))

            class Read:
                async def execute(self, material):
                    assert material == code
                    return stock

            answer = (await create_query_stock_node(Read())(state))["answer"]
        rows.append({**case, "answer": answer, **score(answer, case["fields"], stock)})
    return {"answers": rows, "answer_counts": {"total": len(rows), "pass": sum(r["passed"] for r in rows),
            "macro_f1": sum(r["f1"] for r in rows)/len(rows),
            "grounded": sum(r["grounded"] for r in rows)}}
