from urllib.parse import quote

import httpx
from wms_agent.apps.warehouse.ports.errors import query_error


async def read_inventory(client, code, *, locations=False):
    label = "库位" if locations else "库存"
    prefix = "api/wms/inventory/location/" if locations else "api/wms/inventory/"
    try:
        response = await client.get(prefix + quote(code, safe=""))
    except httpx.TimeoutException as exc:
        raise query_error("UPSTREAM_TIMEOUT", label) from exc
    except httpx.HTTPError as exc:
        raise query_error("UPSTREAM_UNAVAILABLE", label) from exc

    status = response.status_code
    if not response.is_success:
        category = {401: "UNAUTHORIZED", 403: "FORBIDDEN", 429: "RATE_LIMITED",
                    408: "UPSTREAM_TIMEOUT", 504: "UPSTREAM_TIMEOUT"}.get(status)
        if status in (400, 404):
            try:
                body = response.json()
            except ValueError:
                body = None
            if isinstance(body, dict) and (body.get("code") == "INVENTORY_NOT_FOUND" or
                    body.get("message") == f"物料库存不存在，materialCode={code}"):
                category = "NOT_FOUND"
        raise query_error(category or ("UPSTREAM_UNAVAILABLE" if status >= 500 else "QUERY_FAILED"), label)
    try:
        data = response.json()
        if not isinstance(data, dict) or data.get("materialCode") != code:
            raise ValueError()
        return data
    except ValueError as exc:
        raise query_error("INVALID_RESPONSE", label) from exc


def quantity(value):
    if type(value) is not int or value < 0:
        raise ValueError("invalid quantity")
    return value
