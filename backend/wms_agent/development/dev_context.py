"""Opt-in local development identity for the existing chat dependencies only."""
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request

from wms_agent.apps.warehouse.api.dependencies import get_request_context
from wms_agent.apps.warehouse.api.dto.chat import ChatRequest
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent.config import Settings


def install_dev_context(app: FastAPI, settings: Settings):
    if not settings.dev_auth_enabled or settings.app_env != "development":
        raise ValueError("Development identity disabled")

    def local_context(request: Request, body: ChatRequest) -> RequestContext:
        trusted = get_request_context(request)
        if trusted:
            return trusted
        headers = request.headers
        if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
                or headers.get("host") not in {"127.0.0.1:8000", "localhost:8000"}
                or headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173"}
                or headers.get("x-forwarded-for") not in {"127.0.0.1", "::1", "::ffff:127.0.0.1"}):
            raise HTTPException(403, "开发身份仅限本机 5173 代理")
        return RequestContext(user_id=settings.dev_user_id, tenant_id=settings.dev_tenant_id,
                              warehouse_id=settings.dev_warehouse_id, request_id=str(uuid4()),
                              conversation_id=body.conversation_id)

    app.dependency_overrides[get_request_context] = local_context

    @app.post("/api/dev/context-check", include_in_schema=False)
    def check(context: RequestContext = Depends(local_context)):
        return {"ready": bool(context.user_id and context.tenant_id and context.warehouse_id)}
