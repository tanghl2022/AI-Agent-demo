from types import SimpleNamespace as N
from unittest.mock import AsyncMock
import pytest
from wms_mcp.tools.advice import register_advice


@pytest.mark.parametrize("action",["issues","resolve","feedback","reference","unknown"])
async def test_knowledge_feedback(action):
    tools = {}
    server = N(tool=lambda **kwargs: lambda f: tools.setdefault(f.__name__, f))
    register_advice(server, "token")
    client = N(post=AsyncMock(return_value=N(status_code=200,json=lambda:{})))
    ctx = N(request_context=N(request=N(headers={"authorization":"Bearer token"}),
            lifespan_context=N(http_client=client)))
    result = await tools["wms_knowledge"](action,{},ctx)
    if action == "unknown":
        assert result["status"] == 400
        client.post.assert_not_awaited()
    else:
        client.post.assert_awaited_once_with("api/wms/knowledge/"+action,json={},headers={})
