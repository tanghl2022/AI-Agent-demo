"""Single tenant/warehouse per deployment until business tables are partitioned."""
from contextvars import ContextVar
from hashlib import sha256
import json
import re
import jwt
from fastapi import HTTPException, Request
from starlette.responses import JSONResponse

principal = ContextVar("identity", default=None)
ROLES = {"reader": {"inventory:read"}, "operator": {"inventory:read", "freeze:request"},
         "approver": {"inventory:read", "freeze:approve"}, "auditor": {"monitor:read"}}


def allowed(permission):
    who = principal.get()
    return permission in ROLES[who["role"]] if who else permission == "inventory:read"


def scoped(thread):
    who = principal.get()
    if not who:
        return thread
    parts = [who[k] for k in ("tenant","warehouse","sub","role")] + [thread]
    return "jwt-"+sha256(json.dumps(parts).encode()).hexdigest()


class Authenticate:
    def __init__(self, app, cfg):
        self.app, self.cfg = app, cfg

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        req = Request(scope)
        raw = req.headers.get("authorization", "")
        try:
            if not raw.startswith("Bearer "):
                raise jwt.InvalidTokenError()
            who = jwt.decode(raw[7:], self.cfg.jwt_key, algorithms=["HS256"], audience="wms-agent",
                             issuer="wms", options={"require":["exp","sub","tenant","warehouse","role"],
                                                    "strict_aud": True})
            if (who["tenant"] != self.cfg.advice_tenant or who["warehouse"] != self.cfg.advice_warehouse
                    or not isinstance(who["role"], str) or who["role"] not in ROLES
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", who["sub"])):
                raise jwt.InvalidTokenError()
        except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
            return await JSONResponse({"detail":"身份凭证无效"}, 401)(scope, receive, send)
        user = principal.set(who)
        try:
            if not allowed("inventory:read") and req.url.path != "/api/ops/metrics":
                return await JSONResponse({"detail":"权限不足"}, 403)(scope, receive, send)
            await self.app(scope, receive, send)
        finally:
            principal.reset(user)


def install_identity(app, cfg):
    from .apps.warehouse.api.dependencies import get_request_context
    from .apps.warehouse.api.dto.chat import ChatRequest
    from .apps.warehouse.models.request_context import RequestContext
    from .telemetry import trace_id, summary
    if (cfg.dev_auth_enabled or len(cfg.jwt_key.encode()) < 32 or not cfg.advice_tenant
            or not cfg.advice_warehouse or cfg.inventory_tool_source != "mcp" or not cfg.mcp.token):
        raise ValueError("JWT 需要独立密钥、实例范围、MCP 认证并关闭开发身份")
    if cfg.proposal_key and cfg.proposal_key == cfg.jwt_key:
        raise ValueError("审批签名必须使用独立密钥")
    app.add_middleware(Authenticate, cfg=cfg)

    def context(body: ChatRequest):
        who = principal.get()
        return RequestContext(user_id=who["sub"], tenant_id=who["tenant"], warehouse_id=who["warehouse"],
                              conversation_id=body.conversation_id, request_id=trace_id())
    app.dependency_overrides[get_request_context] = context

    @app.get("/api/ops/metrics")
    def metrics():
        if not allowed("monitor:read"):
            raise HTTPException(403)
        return summary(app.state.traces)
