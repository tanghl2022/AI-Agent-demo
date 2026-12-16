"""Repeated MCP handshakes must not reload the CA bundle."""
import ssl

import pytest


@pytest.mark.asyncio
async def test_verified_context_reused_across_stateless_requests(monkeypatch):
    from wms_agent.integrations.mcp import client
    from wms_agent.integrations.mcp.config import McpSettings
    from wms_mcp import server
    from test_mcp_inventory import serve

    for context in (client._TLS_CONTEXT, server._TLS_CONTEXT):
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname

    def unexpected_reload(*args, **kwargs):
        pytest.fail("reloaded CA bundle during request")

    monkeypatch.setattr(ssl, "create_default_context", unexpected_reload)
    async with serve(server.create_server().streamable_http_app()) as url:
        for _ in range(2):
            assert await client.discover_wms_tools(McpSettings(url=url))
