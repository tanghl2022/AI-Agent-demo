import logging
from typing import Any
from .parameter_validation import _do_validate
from wms_agent.apps.warehouse.models.request_context import RequestContext

from wms_agent.apps.warehouse.subagents.inventory_analysis.agent import (
    InventoryAnalysisSubAgent,
)

logger = logging.getLogger(__name__)


class InventoryAnalysisNode:
    """
    库存异常分析节点。

    职责：
    1. 从 Main Graph State 获取用户问题；
    2. 调用 InventoryAnalysisSubAgent；
    3. 将分析结果写回 Graph State。

    注意：
    Node 本身不负责 Tool Calling。
    Tool Calling 属于 SubAgent 的职责。
    """

    def __init__(
        self,
        *,
        subagent: InventoryAnalysisSubAgent,
    ):
        self._subagent = subagent

    async def __call__(
        self,
        state: dict[str, Any],
    ) -> dict[str, Any]:

        validation = _do_validate({**state, "intent": "INVENTORY_ANALYSIS"})
        if validation["status"] != "RUNNING":
            return validation

        question = state.get(
            "user_message",
            ""
        )

        logger.info(
            "[InventoryAnalysisNode] "
            "开始库存分析",
        )

        analysis_request = {
            "analysisType": "AVAILABLE_STOCK_LOW",
            "materialCode": validation["material_code"],
            "userMessage": question,
            "requestContext": RequestContext.model_validate(state["request_context"]).model_dump(
                mode="json", by_alias=True),
        }

        result = await self._subagent.analyze(
            question, material_code=validation["material_code"]
        )

        logger.info(
            "[InventoryAnalysisNode] "
            "库存分析完成"
        )

        return {
            "analysis_request": analysis_request,
            "answer": result.answer,
            "status": result.status,
            "analysis_evidence": result.evidence,
            "active_workflow": None,
        }
