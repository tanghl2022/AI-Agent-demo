"""Verify JWT and consume the current WMS authorization without caching grants."""
from contextvars import ContextVar
from hashlib import sha256
import json
import re
import time
import jwt
from fastapi import HTTPException, Request
from starlette.responses import JSONResponse

principal = ContextVar("identity", default=None)



async def access_profile(settings, who):
    from .integrations.mcp.client import session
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


async def session_identity(settings, token):
    if not re.fullmatch(r"ws_[a-f0-9]{64}",token):
        return None
    marker = principal.set({"_session":token})
    try:
        profile = await access_profile(settings, principal.get())
        if not profile:
            return None
        return dict(sub=profile["user"], tenant=profile["tenant"], warehouse=profile["warehouse"],
                    role=profile["role"], permissions=profile["permissions"], exp=int(time.time())+30,
                    _session=token), profile
    finally:
        principal.reset(marker)


def allowed(permission):
    who = principal.get()
    return permission in who.get("permissions", ()) if who else permission == "inventory:read"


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
        if raw.startswith("Bearer ws_"):
            try:
                result = await session_identity(self.cfg.mcp, raw[7:])
            except Exception:
                return await JSONResponse({"detail":"授权服务不可用"},503)(scope,receive,send)
            if not result:
                return await JSONResponse({"detail":"登录已失效"},401)(scope,receive,send)
            return await self.dispatch(scope,receive,send,req,*result)
        try:
            if not raw.startswith("Bearer "):
                raise jwt.InvalidTokenError()
            who = jwt.decode(raw[7:], self.cfg.jwt_key, algorithms=["HS256"], audience="wms-agent",
                             issuer="wms", options={"require":["exp","sub","tenant","warehouse","role"],
                                                    "strict_aud": True})
            if not all(isinstance(who[k], str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", who[k])
                       for k in ("sub","tenant","warehouse","role")):
                raise jwt.InvalidTokenError()
        except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
            return await JSONResponse({"detail":"身份凭证无效"}, 401)(scope, receive, send)
        who.pop("_session", None)
        return await self.dispatch(scope,receive,send,req,who)

    async def dispatch(self,scope,receive,send,req,who,profile=None):
        who.pop("permissions", None)
        user = principal.set(who)
        try:
            try:
                profile = profile or await access_profile(self.cfg.mcp, who)
            except Exception:
                return await JSONResponse({"detail":"WMS 授权服务不可用"}, 503)(scope,receive,send)
            if not profile:
                return await JSONResponse({"detail":"当前仓库未授权"}, 403)(scope,receive,send)
            who["permissions"] = profile["permissions"]
            from .telemetry import current
            if current.get() is not None:
                current.get()["user"] = who["sub"]
                current.get()["scope"] = (who["tenant"], who["warehouse"])
            if req.url.path == "/api/agent/access" and req.method == "GET":
                return await JSONResponse(profile, headers={"Cache-Control":"no-store"})(scope,receive,send)
            if not allowed("inventory:read") and req.url.path not in ("/api/ops/metrics", "/api/ops/activity"):
                return await JSONResponse({"detail":"权限不足"}, 403)(scope, receive, send)
            await self.app(scope, receive, send)
        finally:
            principal.reset(user)


def install_identity(app, cfg):
    from .apps.warehouse.api.dependencies import get_request_context
    from .apps.warehouse.api.dto.chat import ChatRequest
    from .apps.warehouse.models.request_context import RequestContext
    from .telemetry import trace_id, summary
    if (cfg.dev_auth_enabled or len(cfg.jwt_key.encode()) < 32 or cfg.inventory_tool_source != "mcp" or not cfg.mcp.token):
        raise ValueError("JWT 需要独立密钥、实例范围、MCP 认证并关闭开发身份")
    if cfg.proposal_key and cfg.proposal_key == cfg.jwt_key:
        raise ValueError("审批签名必须使用独立密钥")
    app.add_middleware(Authenticate, cfg=cfg)

    def context(body: ChatRequest):
        who = principal.get()
        return RequestContext(user_id=who["sub"], tenant_id=who["tenant"], warehouse_id=who["warehouse"],
                              conversation_id=body.conversation_id, request_id=trace_id())
    app.dependency_overrides[get_request_context] = context

    @app.get("/api/ops/activity")
    async def activity(start: int, end: int, page: int = 1, user: str = "", path: str = "",
                       trace: str = "", model: str = "", intent: str = "",
                       called: bool | None = None, success: bool | None = None):
        from .activity import history, report
        from asyncio import to_thread
        if not allowed("monitor:read"):
            raise HTTPException(403)
        if not 0 <= start < end <= 4102444800000 or end-start > 31*86400000 or page < 1:
            raise HTTPException(422, "请选择 31 天以内的有效时间范围")
        who = principal.get()
        pool = getattr(getattr(app.state, "runtime", None), "activity_pool", None)
        rows, storage = await history(pool, app.state.traces, (who["tenant"], who["warehouse"]), start, end)
        data = await to_thread(report, rows, page, end-start <= 86400000, user=user, path=path,
                               trace=trace, model=model, intent=intent, called=called, success=success)
        return JSONResponse(dict(data, storage=storage), headers={"Cache-Control":"no-store"})

    @app.get("/api/ops/metrics")
    def metrics():
        if not allowed("monitor:read"):
            raise HTTPException(403)
        who = principal.get()
        scope = (who["tenant"], who["warehouse"])
        return summary(row for row in app.state.traces if row.get("scope") == scope)
