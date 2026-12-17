"""通过 WMS MCP 获取 Java 校验后的授权范围。"""
from .client import session


async def access_profile(settings, who):
    async with session(settings) as client:
        reply = await client.call_tool("wms_access", {})
        result = reply.structuredContent
        if reply.isError or not result or result.get("success") is not True:
            return None
        profile = result["data"]
        if not who.get("_session") and any(profile.get(k) != who[v] for k,v in (
            ("tenant","tenant"),("warehouse","warehouse"),("user","sub"),("role","role"))):
            return None
        if not isinstance(profile.get("permissions"), list):
            return None
        return profile
