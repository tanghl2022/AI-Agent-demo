from .registry import Executor, REGISTRY, RECORDS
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
    invoke = _reader(settings, "wms_documents")
    grouped = _reader(settings, "wms_overview")

    async def read(kind, filters):
        return await invoke({"kind": kind, "filters": filters})

    async def batch(checks):
        reply = await grouped({"views":[dict(kind=k, filters=f) for _, k, f in checks]})
        items = reply.get("items")
        if not isinstance(items, list) or len(items) != len(checks):
            return [{"success":False} for _ in checks]
        return items

    read.overview_batch = batch
    return read


def records_reader(settings, name=RECORDS):
    invoke = _reader(settings, name)
    return lambda kind, material, page: invoke({"kind": kind, "material": material, "page": page})


def _reader(settings, name):
    gate = Executor(name, settings.timeout)

    async def read(arguments):
        async def invoke():
            async with session(settings) as client:
                reply = await client.call_tool(name, arguments)
                if reply.isError or not isinstance(reply.structuredContent, dict):
                    raise ValueError("无效单据响应")
                return reply.structuredContent
        return await gate.read(invoke)
    return read
