"""V124 合成场景。只替换业务读取器，可独立选择是否联机调用规划模型。"""
import argparse
import asyncio
import json
from types import SimpleNamespace
from wms_agent.apps.warehouse.agent.capabilities.search import search
from wms_agent.apps.warehouse.agent.planning import workflow
from wms_agent.apps.warehouse.agent.planning.contracts import LABELS
from wms_agent.apps.warehouse.agent.investigation import Investigation
from wms_agent.apps.warehouse.agent.read_intent import ReadAccess
from wms_agent.security.context import principal


def retrieval():
    """冻结的改写集，分别记录首选和候选截断后的遗漏。"""
    questions = {
        "stock":"现阶段 MAT009 的可用量是多少",
        "locations":"MAT609 对应的货位帮我找一下",
        "shipments":"今天客户催着要的发货明细",
        "receipts":"帮忙核实一下收货进展",
        "holds":"谁把 MAT002 的余量占用了",
        "knowledge":"查一下岗位职责里是怎么写的",
        "warehouse":"这班仓储收发量怎么样",
        "devices":"演练环境下设备整体运行怎么样",
        "alarms":"演练现场有没有故障报警",
        "device":"指定编号的演练单机是否运行",
    }
    ranks = {key:list(search(text, LABELS)) for key,text in questions.items()}
    return dict(total=len(ranks), first=sum(keys[0] == key for key,keys in ranks.items()),
                missing=[key for key,keys in ranks.items() if key not in keys],
                other_first={key:keys[0] for key,keys in ranks.items() if keys[0] != key})


async def investigate(case, planner):
    """同一问题替换首查结果，检查是否随证据改变行动。"""
    calls = []
    async def read(kind, filters):
        calls.append(kind)
        assert kind in {"shipments","holds"} and filters["material"] == "MAT900"
        rows = [] if case == "empty" or (case == "conflict" and kind == "holds") else [
            dict(doc="PRIVATE", material="MAT900", lot="", planned=3, actual=0,
                 state="SHORT" if kind == "shipments" else "HELD", evidence="")]
        return dict(success=True, data=dict(warehouse="isolated",summary="",rows=rows,
                    total=len(rows) + int(case == "truncated")))

    async def stock(code):
        assert code == "MAT900"
        calls.append("stock")
        return SimpleNamespace(material_code=code,total_qty=8,reserved_qty=7,frozen_qty=0,available_qty=1)

    access = ReadAccess(read, None, investigation=Investigation(None, SimpleNamespace(query_stock=stock)),
                        planner=planner)
    token = principal.set(dict(tenant="test",warehouse="isolated"))
    try:
        text = "今天 MAT900 的出库订单缺货，能帮我追查原因吗？"
        result = await workflow.ainvoke({"text":text}, context=access)
    finally:
        principal.reset(token)
    limited = case in {"empty", "truncated"}
    passed = (not result["fallback"] and calls == ["shipments"] if limited else
              sorted(calls) == ["holds","shipments","stock"] and "不能确认" in result["answer"]
              and ("记录不一致" in result["answer"]) == (case == "conflict"))
    return dict(case=case, calls=calls, passed=passed, stop=result.get("runtime_stop"))


async def multi_goal(model, planner):
    """从原始口语开始，检验模型拆解、不同目标的过滤范围和实际读取。"""
    from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import create_intent_recognition_node
    text = "今天没收齐的有哪些，哪些货还没发走，MAT900 又被谁占着？"
    calls = []

    async def read(kind, filters):
        calls.append((kind, filters.get("material"), filters.get("state")))
        return dict(success=True, data=dict(warehouse="isolated", summary="", rows=[], total=0))

    access = ReadAccess(read, None, planner=planner)
    token = principal.set(dict(tenant="test", warehouse="isolated"))
    try:
        node = create_intent_recognition_node(model)
        intent = await node(dict(user_message=text), SimpleNamespace(context=access))
        targets = intent["turn_targets"]
        if targets:
            await workflow.ainvoke(dict(text=text, targets=targets, draft=intent["turn_draft"]), context=access)
    finally:
        principal.reset(token)
    expected = {("receipts",None,"UNFINISHED"), ("shipments",None,"UNFINISHED"), ("holds","MAT900","HELD")}
    return dict(case="multi_goal", calls=calls, goals=len(targets),
                passed=len(targets) == len(calls) == len(expected) and set(calls) == expected)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    report = retrieval()
    print(json.dumps(report, ensure_ascii=False))
    failed = bool(report["missing"])
    if args.live:
        from langchain_openai import ChatOpenAI
        from wms_agent.config import load_settings
        from wms_agent.apps.warehouse.agent.planning.planner import create_planner
        settings = load_settings()
        model = ChatOpenAI(model=settings.llm_model, base_url=settings.llm_base_url,
                           api_key=settings.llm_api_key, max_retries=0)
        planner = create_planner(model)
        row = await multi_goal(model, planner)
        print(json.dumps(row, ensure_ascii=False))
        failed |= not row["passed"]
        for case in ("occupied", "empty", "conflict", "truncated"):
            row = await investigate(case, planner)
            print(json.dumps(row, ensure_ascii=False))
            failed |= not row["passed"]
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
