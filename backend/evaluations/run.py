"""Run from backend: python -m evaluations.run [--live] [--suite intent|agent|answer|all]."""
import argparse
import asyncio
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from .answer import evaluate_answers
from .regressions import evaluate as regressions
from .retrieval import evaluate as retrieval

from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import (
    create_intent_recognition_node, rule_intent,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


async def evaluate(live):
    model_name = None
    if live:
        from langchain_openai import ChatOpenAI
        from wms_agent.config import load_settings
        settings = load_settings()
        if not settings.llm_api_key:
            raise SystemExit("缺少 LLM_API_KEY")
        model_name = settings.llm_model
        node = create_intent_recognition_node(ChatOpenAI(
            model=model_name, base_url=settings.llm_base_url, api_key=settings.llm_api_key,
            timeout=20, max_retries=0))
    rows = []
    for number, line in enumerate((HERE/"intent.jsonl").read_text(encoding="utf8").splitlines(), 1):
        case = json.loads(line)
        start = perf_counter()
        direct = rule_intent(case["text"])
        row = dict(case=number, source="rule" if direct else "model", critical=case.get("critical", False))
        if direct:
            actual = [direct.intent.value, direct.material_code, direct.quantity]
        elif not live:
            rows.append(dict(row, status="skipped"))
            continue
        else:
            try:
                result = await node(dict(user_message=case["text"], pending_intent=case.get("pending"),
                                         missing_parameters=["quantity"] if case.get("pending") else []))
                actual = [result["turn_intent"], result["turn_material_code"], result["turn_quantity"]]
            except Exception as exc:
                rows.append(dict(row, status="error", error=type(exc).__name__))
                continue
        expected = [case["intent"], case.get("material"), case.get("quantity")]
        if "targets" in case:
            expected.append(case["targets"])
            actual.append(len(direct.targets) if direct else len(result["turn_targets"]))
        if case.get("grounded"):
            expected.append(True)
            actual.append(not direct and bool(result.get("turn_diagnosis_goal")))
        if case.get("material_pair"):
            expected.append(True)
            from wms_agent.apps.warehouse.agent.planning.routing import material_pair
            actual.append(material_pair(case["text"], direct) if direct else bool(result.get("turn_material_pair")))
        if "investigate" in case:
            expected.append(case["investigate"])
            actual.append(direct.investigate if direct else result["turn_draft"].get("analysis", False))
        if "focus" in case:
            expected.append(case["focus"])
            actual.append([f.value for f in direct.query_focus] if direct else result["turn_query_focus"])
        rows.append(dict(row, status="pass" if actual == expected else "fail", expected=expected,
                         actual=actual, ms=round(1000*(perf_counter()-start))))
    return {"model": model_name, "cases": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--suite", choices=["all","intent","agent","answer"], default="all")
    args = parser.parse_args()
    report = {}
    if args.suite in ("all", "intent"):
        report = asyncio.run(evaluate(args.live))
        for source in ("rule", "model", "critical"):
            subset = [r for r in report["cases"] if (r["critical"] if source == "critical" else r["source"] == source)]
            report[source + "_counts"] = {s: sum(r["status"] == s for r in subset)
                                         for s in ("pass","fail","error","skipped")}
    if args.suite in ("all", "answer"):
        report.update(asyncio.run(evaluate_answers()))
    if args.suite in ("all", "agent"):
        report["regressions"] = regressions()
        report["retrieval"] = [retrieval(s) for s in ("bm25","vector","hybrid","rerank")]
        files = [*(f"test_v{version}" for version in range(67,81)), "test_runtime114","test_runtime115","test_runtime116", *[f"test_v{version}" for version in range(117, 131)],"test_references104","test_knowledge103","test_fusion102","test_knowledge97", "test_retrieval91","test_plan90","test_goals85", "test_diagnosis64","test_decision65","test_catalog66","test_planning","test_devices","test_workbench","test_intent58","test_daily","test_inquiry56","test_v30","test_iterations","test_knowledge_center","test_health","test_knowledge","test_proposal_contract","test_identity","test_judge","test_meter","test_registry","test_lab", "test_stock_focus", "test_v2_read", "test_release_evaluation", "test_mcp_inventory",
                 "test_mcp_failures", "test_inventory_analysis_context", "test_advice", "test_architecture"]
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q",
                               *[f"backend/tests/{f}.py" for f in files]], cwd=ROOT)
        report["agent_exit"] = proc.returncode
    path = HERE / (f"{args.suite}-live.json" if args.live else f"{args.suite}-offline.json")
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    print(path, {k:v for k,v in report.items() if k not in ("cases", "answers","retrieval","regressions")})
    failures = [r for r in report.get("regressions",[]) if not r["passed"]]
    if report.get("retrieval"):
        failures.extend(r for r in report["retrieval"][-1]["cases"] if not r["passed"])
    return int(bool(failures) or bool(report.get("agent_exit")) or any(not r["passed"] for r in report.get("answers", [])) or any(
        row["status"] in ("fail","error") for row in report.get("cases", [])))


if __name__ == "__main__":
    sys.exit(main())
