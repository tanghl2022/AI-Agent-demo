"""The simulator has its own credentials and never receives a WMS session."""
from .client import session
from .registry import Executor, REGISTRY


def device_reader(settings):
    gates = {name: Executor(name, settings.timeout) for name, policy in REGISTRY.items() if policy.group == "vcs"}

    async def read(tool, args):
        if tool not in gates:
            raise ValueError("未知设备工具")

        async def invoke():
            async with session(settings, forward_identity=False) as client:
                reply = await client.call_tool(tool, args)
                if reply.isError or not isinstance(reply.structuredContent, dict):
                    return {"success": False, "error": "INVALID_RESPONSE"}
                return reply.structuredContent
        return await gates[tool].read(invoke)
    return read
