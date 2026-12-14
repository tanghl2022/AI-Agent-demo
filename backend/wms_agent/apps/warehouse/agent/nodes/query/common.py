import time
from uuid import uuid4

from wms_agent.apps.warehouse.agent.events.event_context import get_event_publisher
from wms_agent.apps.warehouse.agent.events.event_types import AgentEventType
from wms_agent.apps.warehouse.ports.errors import WmsClientError, query_error


def query_node(name, capability, render):
    async def run(state):
        code = state.get("material_code")
        if not code:
            return {"status": "CLARIFICATION_REQUIRED", "answer": "请提供物料编码。"}
        publisher = get_event_publisher()
        data = {"tool": name, "toolName": name, "materialCode": code, "toolCallId": str(uuid4())}
        start = time.perf_counter()
        if publisher:
            await publisher.publish(AgentEventType.TOOL_START, node=name, status="RUNNING", data=dict(data))
        status = "FAILED"
        try:
            result = await capability.execute(code)
            if result.material_code != code:
                raise query_error("INVALID_RESPONSE", "库存" if name == "query_stock" else "库位")
            answer, fields = render(result, state.get("query_focus") or [])
            data.update(fields)
            status = "SUCCESS"
            return {"status": status, "answer": answer, "active_workflow": None,
                    "error_code": None, "error_message": None}
        except WmsClientError as exc:
            data["errorCode"] = exc.code
            return {"status": status, "answer": str(exc), "active_workflow": None,
                    "error_code": exc.code, "error_message": str(exc)}
        finally:
            if publisher:
                data.update(durationMs=int((time.perf_counter() - start) * 1000), success=status == "SUCCESS")
                await publisher.publish(AgentEventType.TOOL_END, node=name, status=status, data=data)
    return run
