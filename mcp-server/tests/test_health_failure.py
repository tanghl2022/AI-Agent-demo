import httpx
import pytest
from wms_mcp.tools.advice import health_failure


@pytest.mark.parametrize("code", ["HEALTH_HISTORY", "HEALTH_LOTS", "HEALTH_MANIFEST", "HEALTH_MISSING", "unknown"])
def test_health_projection(code):
    response = httpx.Response(503, json=dict(error=code, detail="private", lastDay="private"))
    assert health_failure(response) == dict(success=False, error=code if code != "unknown" else "UPSTREAM_ERROR")
