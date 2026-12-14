import re


def headers(ctx):
    request = getattr(ctx.request_context, "request", None)
    value = request.headers.get("x-trace-id", "") if request else ""
    return {"X-Trace-Id": value} if re.fullmatch("[a-f0-9-]{36}", value) else {}
