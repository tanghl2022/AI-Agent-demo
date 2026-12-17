"""WMS 知识工具适配，凭据只在客户端持有。"""
from .client import session


class KnowledgeClient:
    def __init__(self, settings):
        self.settings = settings

    async def call(self, action, payload):
        from wms_agent.observability.context import current, now
        start = now()
        ok = False
        try:
            data = await self._call(action, payload)
            ok = True
            return data
        finally:
            if current.get() is not None:
                current.get()["tools"].append(dict(server="WMS", name="wms_knowledge",
                    start=start, ms=max(0, now()-start), ok=ok))

    async def _call(self, action, payload):
        async with session(self.settings) as client:
            reply = await client.call_tool("wms_knowledge", {"action": action, "payload": payload})
            result = reply.structuredContent
        if reply.isError or not result or not result.get("success"):
            if result and result.get("status") == 403:
                raise PermissionError
            raise ValueError("操作失败，请核对名称、版本状态和有效切片")
        return result["data"]
