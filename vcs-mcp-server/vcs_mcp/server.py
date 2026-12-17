from contextlib import asynccontextmanager

import httpx
from mcp.server.fastmcp import FastMCP

from vcs_mcp.config import Settings, load_settings
from vcs_mcp.tools.devices import register_devices


def create_server(settings: Settings):
    @asynccontextmanager
    async def lifespan(server):
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{settings.simulator_port}/api/vcs/",
            headers={"Authorization": f"Bearer {settings.simulator_token}"},
            timeout=3, trust_env=False, follow_redirects=False,
        ) as http:
            yield http

    server = FastMCP("vcs-demo", host="127.0.0.1", port=settings.port, lifespan=lifespan,
                     stateless_http=True, json_response=True)
    register_devices(server, settings.token)
    return server


if __name__ == "__main__":
    create_server(load_settings()).run(transport="streamable-http")
