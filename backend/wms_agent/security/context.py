"""请求身份、当前权限与会话隔离键，不依赖 HTTP 或 MCP。"""
from contextvars import ContextVar
from hashlib import sha256
import json

principal = ContextVar("identity", default=None)


def allowed(permission):
    who = principal.get()
    return permission in who.get("permissions", ()) if who else permission == "inventory:read"


def scoped(thread):
    who = principal.get()
    if not who:
        return thread
    parts = [who[k] for k in ("tenant","warehouse","sub","role")] + [thread]
    return "jwt-"+sha256(json.dumps(parts).encode()).hexdigest()
