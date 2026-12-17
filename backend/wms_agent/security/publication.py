"""在发布边界清理凭证。只处理响应副本，不修改业务状态与授权上下文。"""
import re

SECRET = re.compile(
    r"ws_[a-f0-9]{64}|\bBearer\s+[^\s,，]+|\bsk-[\w-]{16,}|"
    r"(?:api[_-]?key|password|access[_-]?token|密码)\s*[:=：]\s*[^\s,，]+", re.I)
PRIVATE = {"authorization","password","apikey","access_token","_session","x-wms-session","api_key"}


def public(value):
    if isinstance(value,str):
        return SECRET.sub("[凭证已隐藏]", value)
    if isinstance(value,list):
        return [public(v) for v in value]
    if isinstance(value,dict):
        return {public(k):public(v) for k,v in value.items() if str(k).lower() not in PRIVATE}
    return value
