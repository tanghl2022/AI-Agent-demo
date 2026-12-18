"""仅补齐首轮遗漏的已绑定目标，图中没有回边，不会重试失败或拒绝的请求。"""
from langgraph.runtime import Runtime
from wms_agent.config import PLANNING
from .collection import collect
from .contracts import Work
from .coverage import coverage


async def fill_gaps(state: Work, runtime: Runtime):
    missing = [row["capability"] for row in coverage(state)
               if not row["covered"] and row["capability"] not in state["results"]]
    if not missing or len(missing) + len(state["tasks"]) > PLANNING.max_tasks:
        return {}
    extra = await collect({**state, "tasks": missing}, runtime)
    return dict(tasks=state["tasks"] + missing, supplemental=missing,
                results={**state["results"], **extra["results"]},
                signals=state["signals"] + extra["signals"])
