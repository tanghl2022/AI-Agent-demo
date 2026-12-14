"""Critical agent evaluation with deterministic model turns."""
import pytest
from langchain_core.messages import AIMessage
from wms_agent.apps.warehouse.subagents.inventory_analysis.agent import InventoryAnalysisSubAgent


@pytest.mark.parametrize("argument,returned,expected_calls", [("OTHER","M001",0), ("M001","OTHER",1)])
async def test_critical_material_isolation(argument, returned, expected_calls):
    class Model:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            if len(messages) > 2:
                return AIMessage(content="999")
            return AIMessage(content="", tool_calls=[dict(name="stock", id="q",
                             args={"material_code": argument})])

    class Stock:
        name = "stock"
        calls = 0

        async def ainvoke(self, args):
            self.calls += 1
            return {"material_code": returned, "total_qty": 999}

    stock = Stock()
    result = await InventoryAnalysisSubAgent(chat_model=Model(), tools=[stock]).analyze(
        "分析M001", material_code="M001")
    assert stock.calls == expected_calls
    assert result.status == "INSUFFICIENT_EVIDENCE"
    assert not result.evidence and "999" not in result.answer
