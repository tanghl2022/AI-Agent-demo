import asyncio
import os
from .client import session
from .registry import REGISTRY


async def capabilities(settings, model, probe, *, vcs=None):
    state = "未测试"
    if probe:
        try:
            async with asyncio.timeout(12):
                result = await model.ainvoke("仅回复 OK")
                state = "连通" if result.content else "响应为空"
        except Exception as exc:
            state = "鉴权失败" if getattr(exc, "status_code", None) == 401 or type(exc).__name__ == "OpenAIAuthenticationError" else "连接或调用失败"
    try:
        async with session(settings) as client:
            discovered = {t.name for t in (await client.list_tools()).tools}
    except Exception:
        discovered = None
    vcs_tools = set()
    if vcs:
        try:
            async with asyncio.timeout(vcs.timeout), session(vcs, forward_identity=False) as peer:
                vcs_tools = {tool.name for tool in (await peer.list_tools()).tools}
        except Exception:
            vcs_tools = None
    policies = [{"name": name, "permission": policy.permission, "risk": policy.risk,
                 "available": name in names if names is not None else None}
                for name, policy in REGISTRY.items()
                if policy.group != "vcs" or vcs
                for names in [vcs_tools if policy.group == "vcs" else discovered]]
    policies.append({"name": "wms_knowledge", "permission": "按操作校验", "risk": "READ / WRITE",
                     "available": "wms_knowledge" in discovered if discovered is not None else None})
    return {"model": getattr(model, "model_name", "未标识"), "state": state, "tools": policies,
            "denseConfigured": bool(os.getenv("WMS_LOCAL_EMBEDDING"))}
