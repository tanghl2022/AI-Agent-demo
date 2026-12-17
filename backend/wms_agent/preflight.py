"""Offline readiness check. Never echo secret values or send probes."""
from importlib.util import find_spec
from os import getenv
from pathlib import Path
from urllib.parse import urlsplit
from wms_agent.config import load_settings


def issues(config):
    errors = []
    if config.dev_auth_enabled or config.app_env != "production":
        errors.append("检查 APP_ENV 与 DEV_AUTH_ENABLED")
    if len(config.jwt_key.encode()) < 32:
        errors.append("WMS_JWT_KEY 缺失或过短")
    if not config.mcp.token:
        errors.append("MCP_ACCESS_TOKEN 缺失")
    if config.proposal_key and len(config.proposal_key.encode()) < 32:
        errors.append("WMS_PROPOSAL_KEY 过短")
    keys = [k for k in (config.jwt_key,config.proposal_key,config.mcp.token,config.llm_api_key) if k]
    if len(set(keys)) < len(keys):
        errors.append("不同服务复用了凭据")
    if not config.llm_api_key or not config.llm_model.strip():
        errors.append("缺少模型凭据或模型名")
    if not config.checkpoint_db_uri:
        errors.append("缺少 CHECKPOINT_DB_URI")
    for name,url in [("LLM_BASE_URL",config.llm_base_url),("MCP_SERVER_URL",config.mcp.url)]:
        parsed = urlsplit(url)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            errors.append(name+" 地址不合规")
        elif parsed.scheme!="https" and parsed.hostname not in {"localhost","127.0.0.1","::1"}:
            errors.append(name+" 非回环明文连接，需核对传输保护")
    for name in ("WMS_LOCAL_EMBEDDING","WMS_LOCAL_RERANKER"):
        path = getenv(name)
        if path and (not Path(path).is_dir() or not find_spec("sentence_transformers")):
            errors.append(name+" 缺少模型目录或运行依赖")
    if getenv("WMS_LOCAL_RERANKER") and not getenv("WMS_LOCAL_EMBEDDING"):
        errors.append("精排需配置本地向量模型")
    return errors


if __name__=="__main__":
    try:
        findings = issues(load_settings())
    except (ValueError, OSError):
        findings = ["无法解析配置，请检查环境变量格式"]
    print("\n".join(findings) if findings else "离线配置检查通过，外部依赖仍需联调。")
    raise SystemExit(int(bool(findings)))
