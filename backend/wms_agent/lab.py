"""Explicit loopback-only lab, separate from the production app and databases."""
import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
import uvicorn

from .apps.warehouse.api.agent_stream_router import router
from .apps.warehouse.api.dependencies import get_agent_service, get_request_context
from .apps.warehouse.api.dto.agent_stream_request import AgentStreamRequest
from .apps.warehouse.models.request_context import RequestContext
from .apps.warehouse.agent.container import create_agent_container
from .apps.warehouse.services.mcp_queries import McpQueries
from .apps.warehouse.services.wms_query_service import WmsQueryService
from .config import load_settings
from .integrations.mcp.advice import advice_reader
from .integrations.mcp.client import discover_wms_tools
from .integrations.mcp.config import McpSettings

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend/dist"
ORIGIN = "http://127.0.0.1:8010"


class ReadOnly:
    async def start(self, **kwargs):
        return {"status": "FAILED", "message": "本机演示只允许查询，不创建审批或执行写操作。"}


def lab_app(service):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    token = secrets.token_urlsafe(32)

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
        return RequestContext(request_id=str(uuid.uuid4()), conversation_id=body.conversation_id,
                              tenant_id="lab", warehouse_id="demo", user_id="reader")

    app.dependency_overrides[get_request_context] = identity
    app.dependency_overrides[get_agent_service] = lambda: service
    app.include_router(router)
    app.mount("/assets", StaticFiles(directory=DIST/"assets", check_dir=False))
    return app


@asynccontextmanager
async def fixture_mcp():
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
                yield McpSettings(url=f"http://127.0.0.1:{sock.getsockname()[1]}/mcp", token=access)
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
    async with fixture_mcp() as settings:
        tools = await discover_wms_tools(settings)
        reads = McpQueries(tools)
        model = ChatOpenAI(model=config.llm_model, api_key=config.llm_api_key,
                           base_url=config.llm_base_url, timeout=40, max_retries=0)
        service = create_agent_container(chat_model=model, query_service=WmsQueryService(reads, reads),
            checkpointer=InMemorySaver(), freeze_workflow_service=ReadOnly(), analysis_tools=tools).agent_service
        from .knowledge import Index
        from .apps.warehouse.agent.investigation import Investigation
        service.investigation = Investigation(Index(ROOT/"backend/evaluations/corpus/lab.json"), reads)
        service.advice_reader = advice_reader(settings)
        service.advice_scope = ("lab", "demo")
        server = uvicorn.Server(uvicorn.Config(lab_app(service), host="127.0.0.1", port=8010, proxy_headers=False))
        async with asyncio.timeout(3.95 * 3600):
            await server.serve()


if __name__ == "__main__":
    asyncio.run(main())
