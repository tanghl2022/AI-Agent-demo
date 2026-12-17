from datetime import date
from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest

from wms_agent.security.context import principal
from wms_agent.apps.warehouse.agent.graph.builder import create_agent_main_graph
from wms_agent.apps.warehouse.agent.nodes.agent.context_merge import merge_agent_context
from wms_agent.apps.warehouse.agent.nodes.agent.intent_recognition import create_intent_recognition_node
from wms_agent.apps.warehouse.agent.nodes.agent.parameter_validation import validate_agent_parameters
from wms_agent.apps.warehouse.agent.nodes.agent.route_event import route_event_node
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.models.request_context import RequestContext


@pytest.fixture
def chat():
    model = AsyncMock()
    node = create_intent_recognition_node(N(with_structured_output=lambda *a, **kw: model))

    def unexpected(state):
        pytest.fail(str(state.get("intent")))

    graph = create_agent_main_graph(node, merge_agent_context, validate_agent_parameters,
                                    route_event_node, unexpected, unexpected, unexpected,
                                    unexpected, unexpected, inventory_analysis_node=unexpected)
    agent = AgentService(graph)
    agent.documents = AsyncMock(return_value=dict(success=True, data=dict(
        warehouse="W", day=str(date.today()), rows=[], total=0, summary="已核对")))
    agent.rag = N(answer=AsyncMock(return_value="制度依据"), model=model)
    token = principal.set(dict(tenant="T", warehouse="W", sub="u", role="operator"))

    async def ask(text, thread="c"):
        ctx = RequestContext(request_id="r", conversation_id=thread, tenant_id="T", warehouse_id="W", user_id="u")
        return await agent.chat(thread, text, request_context=ctx)

    try:
        yield ask, agent, model
    finally:
        principal.reset(token)
