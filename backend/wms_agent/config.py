"""在应用创建时读取配置，测试可直接构造 Settings。"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv
from wms_agent.integrations.wms.config import WmsSettings
from wms_agent.integrations.mcp.config import McpSettings


@dataclass(frozen=True, slots=True)
class PlanningLimits:
    """复合规划与诊断共享同一请求预算，包含条件补查。"""
    skill_body_chars: int = 1200  # 单个在线调查方法的正文上限
    max_tasks: int = 6
    runtime_seconds: int = 45
    search_limit: int = 6
    preview_limit: int = 3  # 首轮仅对最相关的能力披露详细描述
    max_parallel: int = 5
    task_seconds: int = 14
    inference_seconds: int = 7
    max_model_calls: int = 3
    extra_review_calls: int = 2  # 仅允许有新增证据且用量完整的自主复核使用
    max_known_tokens: int = 12000
    max_output_tokens: int = 320


PLANNING = PlanningLimits()


@dataclass(frozen=True)
class MemoryLimits:
    capacity: int = 500
    ttl_seconds: int = 1800


MEMORY = MemoryLimits()


@dataclass(frozen=True, slots=True)
class Settings:
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = field(default="", repr=False)
    llm_model: str = "gpt-4o-mini"
    checkpoint_db_uri: str = field(default="", repr=False)
    audit_db_uri: str = field(default="", repr=False)
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    wms: WmsSettings = field(default_factory=WmsSettings)
    inventory_tool_source: str = "mcp"
    mcp: McpSettings = field(default_factory=McpSettings)
    vcs: McpSettings | None = None
    knowledge_manifest: str = ""
    advice_tenant: str = ""
    advice_warehouse: str = ""

    jwt_key: str = field(default="", repr=False)
    proposal_key: str = field(default="", repr=False)
    app_env: str = "production"
    dev_auth_enabled: bool = False
    dev_user_id: str = ""
    dev_tenant_id: str = ""
    dev_warehouse_id: str = ""

    def __post_init__(self):
        if self.dev_auth_enabled:
            if self.app_env != "development":
                raise ValueError("DEV_AUTH_ENABLED 仅允许在 development 环境启用")
            if not all(v.strip() for v in (self.dev_user_id, self.dev_tenant_id, self.dev_warehouse_id)):
                raise ValueError("请完整配置 DEV_USER_ID、DEV_TENANT_ID、DEV_WAREHOUSE_ID")
        if self.inventory_tool_source != "mcp":
            raise ValueError("INVENTORY_TOOL_SOURCE 只能为 mcp")

    def validate_runtime(self) -> None:
        """仅在启动真实运行时时验证必需配置。"""
        if not self.checkpoint_db_uri:
            raise ValueError("请配置 CHECKPOINT_DB_URI")
        if not self.llm_api_key:
            raise ValueError("请配置 LLM_API_KEY，兼容服务可使用其要求的占位值")


def load_settings(*, load_env_file: bool = True) -> Settings:
    if load_env_file:
        load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    vcs = None
    if os.getenv("VCS_DEMO_ENABLED") == "true":
        token = os.getenv("VCS_MCP_TOKEN", "")
        if not token or token == os.getenv("MCP_ACCESS_TOKEN"):
            raise ValueError("设备演练需独立 VCS_MCP_TOKEN")
        port = int(os.getenv("VCS_MCP_PORT", "8002"))
        vcs = McpSettings(url=f"http://127.0.0.1:{port}/mcp", token=token, timeout=6)
    return Settings(
        vcs=vcs,
        proposal_key=os.getenv("WMS_PROPOSAL_KEY", ""),
        jwt_key=os.getenv("WMS_JWT_KEY", ""),
        app_env=os.getenv("APP_ENV", "production"),
        dev_auth_enabled=os.getenv("DEV_AUTH_ENABLED", "false").strip().lower() == "true",
        dev_user_id=os.getenv("DEV_USER_ID", "").strip(),
        dev_tenant_id=os.getenv("DEV_TENANT_ID", "").strip(),
        dev_warehouse_id=os.getenv("DEV_WAREHOUSE_ID", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        checkpoint_db_uri=os.getenv("CHECKPOINT_DB_URI", ""),
        audit_db_uri=os.getenv("AUDIT_DB_URI", ""),
        inventory_tool_source=os.getenv("INVENTORY_TOOL_SOURCE", "mcp"),
        knowledge_manifest=os.getenv("WMS_KNOWLEDGE_MANIFEST",""),
        advice_tenant=os.getenv("ADVICE_TENANT_ID", ""),
        advice_warehouse=os.getenv("ADVICE_WAREHOUSE_ID", ""),
        mcp=McpSettings(refresh_seconds=int(os.getenv("MCP_DISCOVERY_INTERVAL_SECONDS", McpSettings().refresh_seconds)),
                        url=os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8001/mcp"),
                        timeout=float(os.getenv("MCP_TIMEOUT", "15")), token=os.getenv("MCP_ACCESS_TOKEN", "")),
        cors_origins=tuple(x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if x.strip()),
        wms=WmsSettings(base_url=os.getenv("WMS_SERVICE_BASE_URL", "http://127.0.0.1:8080"),
                        timeout=float(os.getenv("WMS_SERVICE_TIMEOUT", "10"))),
    )
