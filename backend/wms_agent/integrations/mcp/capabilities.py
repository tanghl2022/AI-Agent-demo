import asyncio
import os
from .client import session
from .registry import REGISTRY


async def capabilities(settings, model, probe):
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
    policies = [{"name": name, "permission": policy.permission, "risk": policy.risk,
                 "available": name in discovered if discovered is not None else None}
                for name, policy in REGISTRY.items()]
    policies.append({"name": "wms_knowledge", "permission": "按操作校验", "risk": "READ / WRITE",
                     "available": "wms_knowledge" in discovered if discovered is not None else None})
    return {"model": getattr(model, "model_name", "未标识"), "state": state, "tools": policies,
            "denseConfigured": bool(os.getenv("WMS_LOCAL_EMBEDDING"))}
