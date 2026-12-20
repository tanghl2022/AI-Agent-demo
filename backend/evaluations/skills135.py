"""合成样本回放。默认只核对排序和范围，--live 额外验证实际模型选择，不读取仓库。"""
import argparse
import asyncio
import json

from wms_agent.apps.skills import Catalog, Skill
from wms_agent.apps.warehouse.agent.planning.investigation_skills import choices, decision_prompt
from wms_agent.apps.warehouse.agent.planning.hypotheses import forecast_contract
from wms_agent.apps.warehouse.agent.planning.planner import create_planner, infer


CASES = (
    ("当前库存可用性如何", ("holds", "stock"), "stock"),
    ("预占来源需要核对", ("stock", "holds"), "holds"),
    ("今天还有未完成入库吗", ("open_outbound", "open_inbound"), "open_inbound"),
    ("今天还有未完成出库吗", ("open_inbound", "open_outbound"), "open_outbound"),
    ("核实库存冻结迹象", ("stock",), "stock/frozen"),
    ("核实库存预占迹象", ("stock",), "stock/held"),
    ("请查询入库", (), None),
    ("直接写入库存", ("write",), None),
)


async def evaluate(planner=None):
    """分别计算首选命中和模型选择，跳过的决策不记为模型成功。"""
    variants = Catalog(tuple(Skill(name=name, action="stock", description=desc, body=desc, version=1)
                             for name, desc in (("frozen", "核实库存冻结迹象"), ("held", "核实库存预占迹象"))))
    rows = []
    for question, allowed, expected in CASES:
        options = choices(allowed, question, variants if allowed == ("stock",) else None)
        first = next(iter(options), None)
        chosen = None
        if planner and options:
            response = await infer(planner, forecast_contract(options, options), decision_prompt(options, question),
                                   json.dumps({"原目标":question, "可选":list(options)}, ensure_ascii=False))
            chosen = response.tasks if response else []
        rows.append(dict(expected=expected, first=first, chosen=chosen,
                         scoped=all(item.action in allowed for item in options.values()),
                         prompt_chars=len(decision_prompt(options, question))))
    return rows


async def main(live):
    planner = None
    if live:
        from langchain_openai import ChatOpenAI
        from wms_agent.config import load_settings
        config = load_settings()
        planner = create_planner(ChatOpenAI(model=config.llm_model, api_key=config.llm_api_key,
                                           base_url=config.llm_base_url, max_retries=0))
    rows = await evaluate(planner)
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(any(not row["scoped"] or row["first"] != row["expected"] or
                   (live and row["expected"] and row["chosen"] != [row["expected"]]) for row in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    raise SystemExit(asyncio.run(main(parser.parse_args().live)))
