"""Explicit loopback-only lab, separate from the production app and databases."""
import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import uuid

from fastapi import FastAPI, HTTPException, Request, Response
import httpx
import re
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
import uvicorn

from wms_agent.apps.warehouse.api.agent_stream_router import router
from wms_agent.apps.warehouse.api.models_router import router as models_router
from wms_agent.apps.warehouse.api.knowledge_router import router as knowledge_router
from wms_agent.apps.warehouse.api.inquiry_router import router as inquiry_router
from wms_agent.apps.warehouse.api.dependencies import get_agent_service, get_request_context
from wms_agent.apps.warehouse.api.dto.agent_stream_request import AgentStreamRequest
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent.apps.warehouse.agent.container import create_agent_container
from wms_agent.apps.warehouse.services.mcp_queries import McpQueries
from wms_agent.apps.warehouse.services.wms_query_service import WmsQueryService
from wms_agent.config import load_settings
from wms_agent.integrations.mcp.advice import advice_reader
from wms_agent.integrations.mcp.client import discover_wms_tools
from wms_agent.integrations.mcp.config import McpSettings

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "frontend/dist"
ORIGIN = "http://127.0.0.1:8010"


class ReadOnly:
    async def start(self, **kwargs):
        return {"status": "FAILED", "message": "本机演示只允许查询，不创建审批或执行写操作。"}


def lab_app(service, system_url=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    token = secrets.token_urlsafe(32)

    @app.middleware("http")
    async def demo_scope(request, call_next):
        from wms_agent.security.context import principal
        from wms_agent.security.identity import session_identity
        who = dict(sub="reader", tenant="lab", warehouse="demo",
                   role="reader", permissions=["inventory:read"])
        raw = request.headers.get("Authorization")
        if raw and request.url.path.startswith("/api/agent/"):
            if not raw.startswith("Bearer ws_"):
                return Response(status_code=401)
            result = await session_identity(service.access_settings,raw[7:])
            if not result:
                return Response(status_code=401)
            who, _ = result
            if "inventory:read" not in who["permissions"] and request.url.path != "/api/agent/access":
                return Response(status_code=403)
        handle = principal.set(who)
        try:
            return await call_next(request)
        finally:
            principal.reset(handle)

    # Same-origin proxy for the isolated lab only. Production routes /api/system to Java directly.
    @app.api_route("/api/system/{path:path}", methods=["GET","POST"])
    async def system(path: str, request: Request):
        if (not system_url or request.headers.get("host") != "127.0.0.1:8010"
                or (request.method=="POST" and request.headers.get("origin") != ORIGIN)
                or not re.fullmatch(r"login|logout|switch|manage/[a-z]+",path)):
            raise HTTPException(403)
        headers={"Content-Type":"application/json","Authorization":request.headers.get("Authorization","")}
        async with httpx.AsyncClient(trust_env=False,timeout=15) as client:
            reply=await client.request(request.method,system_url+"/api/system/"+path,
                                       headers=headers,params=request.query_params if path=="manage/transfers" else None,content=await request.body())
        return Response(reply.content,status_code=reply.status_code,media_type="application/json",
                        headers={"Cache-Control":"no-store"})

    @app.get("/api/agent/access")
    async def access(request: Request):
        from wms_agent.security.context import principal
        from wms_agent.integrations.mcp.access import access_profile
        if (request.headers.get("host") != "127.0.0.1:8010"
                or not secrets.compare_digest(request.cookies.get("lab_session","").encode(), token.encode())):
            raise HTTPException(403)
        profile = await access_profile(service.access_settings, principal.get())
        if not profile:
            raise HTTPException(403)
        return profile

    @app.get("/")
    def index(request: Request):
        if request.headers.get("host") != "127.0.0.1:8010":
            raise HTTPException(403)
        page = (DIST / "index.html").read_text(encoding="utf8")
        response = HTMLResponse(page.replace("<head>", '<head><meta name="wms-lab">'))
        response.set_cookie("lab_session", token, httponly=True, samesite="strict", path="/api/agent")
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def identity(request: Request, body: AgentStreamRequest):
        if (request.headers.get("host") != "127.0.0.1:8010" or request.headers.get("origin") != ORIGIN
                or not secrets.compare_digest(request.cookies.get("lab_session", "").encode(), token.encode())):
            raise HTTPException(403)
        from wms_agent.security.context import principal
        who=principal.get()
        return RequestContext(request_id=str(uuid.uuid4()), conversation_id=body.conversation_id,
                              tenant_id=who["tenant"], warehouse_id=who["warehouse"], user_id=who["sub"])

    app.dependency_overrides[get_request_context] = identity
    app.dependency_overrides[get_agent_service] = lambda: service
    for routes in (router, models_router, knowledge_router, inquiry_router):
        app.include_router(routes)
    app.mount("/assets", StaticFiles(directory=DIST/"assets", check_dir=False))
    return app


@asynccontextmanager
async def fixture_mcp(*, include_java=False):
    from wms_mcp.config import ServerSettings
    from wms_mcp.server import create_server

    java_token, access = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    cwd = Path(os.environ.get("LAB_JAVA_DIR", ROOT/".venv/release-java"))
    java = os.environ.get("LAB_JAVA", "java")
    process = subprocess.Popen([java, "@provider.txt", "--lab"], cwd=cwd,
                               env={**os.environ, "WMS_LAB_JAVA_TOKEN": java_token},
                               stdout=subprocess.PIPE, text=True, errors="replace")
    try:
        def wait_ready():
            for line in process.stdout:
                if line.startswith("PROVIDER_PORT="):
                    return int(line.split("=")[1])
            raise RuntimeError("Java fixture failed to start")
        port = await asyncio.wait_for(asyncio.to_thread(wait_ready), 45)
        server = create_server(ServerSettings(wms_url=f"http://127.0.0.1:{port}",
                                              wms_token=java_token, access_token=access))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            api = uvicorn.Server(uvicorn.Config(server.streamable_http_app(), access_log=False))
            task = asyncio.create_task(api.serve(sockets=[sock]))
            try:
                async with asyncio.timeout(15):
                    while not api.started:
                        if task.done():
                            raise RuntimeError("MCP startup failed")
                        await asyncio.sleep(.05)
                settings = McpSettings(url=f"http://127.0.0.1:{sock.getsockname()[1]}/mcp", token=access)
                yield (settings,f"http://127.0.0.1:{port}") if include_java else settings
            finally:
                api.should_exit = True
                await task
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
        process.stdout.close()


async def main():
    config = load_settings()
    if not config.llm_api_key or not (DIST/"index.html").exists():
        raise RuntimeError("需要配置模型并先构建 frontend")
    async with fixture_mcp(include_java=True) as (settings,system_url):
        tools = await discover_wms_tools(settings)
        reads = McpQueries(tools)
        model = ChatOpenAI(model=config.llm_model, api_key=config.llm_api_key,
                           base_url=config.llm_base_url, timeout=40, max_retries=0)
        service = create_agent_container(chat_model=model, query_service=WmsQueryService(reads, reads),
            checkpointer=InMemorySaver(), freeze_workflow_service=ReadOnly(), analysis_tools=tools).agent_service
        from wms_agent.apps.knowledge.index import Index
        from wms_agent.apps.warehouse.agent.investigation import Investigation
        from wms_agent.integrations.mcp.knowledge import KnowledgeClient
        from wms_agent.apps.knowledge.rag import KnowledgeCenter
        from functools import partial
        from wms_agent.integrations.mcp.capabilities import capabilities
        service.capabilities = partial(capabilities, settings, model)
        service.rag = KnowledgeCenter(KnowledgeClient(settings), model)
        service.investigation = Investigation(Index(ROOT/"backend/evaluations/corpus/lab.json"), reads)
        service.access_settings = settings
        service.advice_reader = advice_reader(settings)
        service.advice_scope = ("lab", "demo")
        server = uvicorn.Server(uvicorn.Config(lab_app(service,system_url), host="127.0.0.1", port=8010, proxy_headers=False))
        async with asyncio.timeout(3.95 * 3600):
            await server.serve()


if __name__ == "__main__":
    asyncio.run(main())
