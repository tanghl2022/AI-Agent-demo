import re


def headers(ctx):
    request = getattr(ctx.request_context, "request", None)
    value = request.headers.get("x-trace-id", "") if request else ""
    result = {"X-Trace-Id": value} if re.fullmatch("[a-f0-9-]{36}", value) else {}
    if request:
        session = request.headers.get("X-Wms-Session", "")
        if re.fullmatch(r"ws_[a-f0-9]{64}", session):
            result["X-Wms-Session"] = session
            return result
        for key in ("X-Wms-Tenant", "X-Wms-Warehouse", "X-Wms-User", "X-Wms-Role"):
            field = request.headers.get(key, "")
            if re.fullmatch("[A-Za-z0-9_-]{1,64}", field):
                result[key] = field
    return result
