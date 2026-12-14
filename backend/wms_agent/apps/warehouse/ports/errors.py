class WmsClientError(RuntimeError):
    """Expose a stable category without upstream payloads."""

    def __init__(self, message: str, *, code: str = "QUERY_FAILED"):
        super().__init__(message)
        self.code = code


def query_error(code: str, subject: str = "库存") -> WmsClientError:
    messages = {
        "NOT_FOUND": "未查询到该物料的库存记录，请检查物料编码。",
        "UPSTREAM_TIMEOUT": f"{subject}查询超时，请稍后重试。",
        "UPSTREAM_UNAVAILABLE": f"{subject}服务暂时不可用，请稍后重试。",
        "INVALID_RESPONSE": f"{subject}数据格式异常，请联系管理员核查。",
        "FORBIDDEN": "当前账号无权查询该数据。",
        "UNAUTHORIZED": "身份验证失败，请重新登录。",
        "RATE_LIMITED": "查询过于频繁，请稍后重试。",
    }
    return WmsClientError(messages.get(code, f"{subject}查询失败，请核实请求或联系管理员。"), code=code)
