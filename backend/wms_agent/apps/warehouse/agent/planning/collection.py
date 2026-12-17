"""共享并发限额、相同查询去重、超时和任务事件。"""
import asyncio
from langgraph.runtime import Runtime
from wms_agent.security.context import principal
from ..events.event_context import get_event_publisher
from ..events.event_types import AgentEventType
from .contracts import LABELS, Work
from .handlers import create_handlers


async def collect(state: Work, runtime: Runtime):
    text, access, who = state["text"], runtime.context, principal.get()
    tasks = state["tasks"]
    signals = []
    gate = asyncio.Semaphore(5)
    pending = {}

    async def fetch(kind, filters):
        async with gate:
            return await access.documents(kind, filters)

    async def documents(kind, filters):
        key = (kind, tuple(sorted(filters.items())))
        if key not in pending:
            pending[key] = asyncio.create_task(fetch(kind,filters))
        return await asyncio.shield(pending[key])

    handlers = create_handlers(text, access, who, documents, signals, gate)

    async def run(key):
        publisher = get_event_publisher()
        async def emit(event, status):
            if publisher:
                await publisher.publish(event,node="investigation",status=status,
                    data={"toolName":LABELS[key],"success":status=="SUCCESS"})
        await emit(AgentEventType.TOOL_START,"RUNNING")
        try:
            result = await asyncio.wait_for(handlers[key](), 14)
            if not result.get("answer"):
                raise ValueError
        except Exception:
            result = dict(status="FAILED", answer=LABELS[key]+"暂不可用，未计为零。")
        await emit(AgentEventType.TOOL_END,result["status"])
        return key, result

    try:
        results = dict(await asyncio.gather(*(run(t) for t in tasks)))
    finally:
        for task in pending.values():
            if not task.done():
                task.cancel()
        await asyncio.gather(*pending.values(), return_exceptions=True)
    return dict(results=results, signals=signals)
