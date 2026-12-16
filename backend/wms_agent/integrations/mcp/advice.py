from .registry import Executor, REGISTRY
from .client import session
from .config import McpSettings


def advice_reader(settings: McpSettings):
    gates = {k: Executor(k, settings.timeout) for k, v in REGISTRY.items() if v.group == "advice"}

    async def read(tool: str, code: str) -> dict:
        if tool not in gates or not settings.token:
            raise ValueError("未配置只读工具")
        async def invoke():
            async with session(settings) as client:
                result = await client.call_tool(tool, {"code": code})
                if result.isError or not isinstance(result.structuredContent, dict):
                    raise ValueError("无有效结果")
                return result.structuredContent
        return await gates[tool].read(invoke)
    return read


def document_reader(settings):
    gate = Executor("wms_documents", settings.timeout)

    async def read(kind, filters):
        async def invoke():
            async with session(settings) as client:
                reply = await client.call_tool("wms_documents", {"kind": kind, "filters": filters})
                if reply.isError or not isinstance(reply.structuredContent, dict):
                    raise ValueError("无效单据响应")
                return reply.structuredContent
        return await gate.read(invoke)
    return read
