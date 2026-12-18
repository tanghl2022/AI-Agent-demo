"""唯一的跨模块组合根：技术资源 → 外部系统 → 业务应用。"""
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from wms_agent.config import Settings
from wms_agent.infrastructure.container import create_infrastructure_container
from wms_agent.apps.warehouse.container import WarehouseContainer, create_warehouse_container
from wms_agent.apps.warehouse.audit.approval_audit_repository import ApprovalAuditRepository
from wms_agent.apps.warehouse.audit.approval_audit_service import ApprovalAuditService
from wms_agent.integrations.mcp.client import discover_wms_tools
from wms_agent.integrations.mcp.advice import advice_reader, document_reader, records_reader


class AnalysisOnly:
    async def start(self, **kwargs):
        return {"status": "FAILED", "message": "助手仅做分析，请在业务页面人工确认。"}


@dataclass(frozen=True, slots=True)
class ApplicationRuntime:
    warehouse: WarehouseContainer
    activity_pool: object = None


@asynccontextmanager
async def create_runtime(settings: Settings) -> AsyncIterator[ApplicationRuntime]:
    async with AsyncExitStack() as stack:
        analysis_tools = await discover_wms_tools(settings.mcp)
        infrastructure = await stack.enter_async_context(create_infrastructure_container(settings))
        if not analysis_tools:
            raise RuntimeError("未发现库存 MCP 工具")
        audit = ApprovalAuditService(ApprovalAuditRepository(infrastructure.audit_pool))

        warehouse = create_warehouse_container(
            proposal_service=AnalysisOnly(),
            inventory_client=None, location_client=None,
            chat_model=infrastructure.chat_model, checkpointer=infrastructure.checkpointer, audit_service=audit,
            analysis_tools=analysis_tools,
        )
        if analysis_tools:
            from wms_agent.apps.knowledge.index import Index
            from wms_agent.apps.warehouse.agent.investigation import Investigation
            from wms_agent.apps.warehouse.services.mcp_queries import McpQueries
            from wms_agent.integrations.mcp.knowledge import KnowledgeClient
            from wms_agent.apps.knowledge.rag import KnowledgeCenter
            from functools import partial
            from wms_agent.integrations.mcp.capabilities import capabilities, ToolDirectory
            directory = await stack.enter_async_context(ToolDirectory(settings.mcp, settings.vcs).running())
            warehouse.agent_service.tool_bindings = directory.bindings
            warehouse.agent_service.capabilities = partial(capabilities, settings.mcp, infrastructure.chat_model, directory=directory)
            warehouse.agent_service.rag = KnowledgeCenter(KnowledgeClient(settings.mcp), infrastructure.chat_model)
            warehouse.agent_service.investigation = Investigation(Index(settings.knowledge_manifest), McpQueries(analysis_tools))
        if analysis_tools and settings.mcp.token:
            warehouse.agent_service.records = records_reader(settings.mcp)
            warehouse.agent_service.documents = document_reader(settings.mcp)
            warehouse.agent_service.advice_reader = advice_reader(settings.mcp)
            warehouse.agent_service.advice_scope = (settings.advice_tenant, settings.advice_warehouse)
        from wms_agent.apps.warehouse.agent.planning import create_planner
        from wms_agent.apps.skills.publication import Publication
        from wms_agent.apps.warehouse.agent.planning.investigation_skills import catalog
        from wms_agent.infrastructure.skill_versions import SkillVersions
        warehouse.agent_service.skills = Publication(
            catalog, SkillVersions(infrastructure.checkpointer, infrastructure.audit_pool))
        warehouse.agent_service.planner = create_planner(infrastructure.chat_model)
        if settings.vcs:
            from wms_agent.integrations.mcp.devices import device_reader
            warehouse.agent_service.devices = device_reader(settings.vcs)
        yield ApplicationRuntime(warehouse, infrastructure.audit_pool)


RuntimeFactory = Callable[[Settings], AbstractAsyncContextManager[ApplicationRuntime]]


def create_lifespan(settings: Settings, runtime_factory: RuntimeFactory):
    @asynccontextmanager
    async def lifespan(app):
        if runtime_factory is create_runtime and settings.app_env == "production" and not settings.jwt_key:
            raise ValueError(
                "生产环境必须配置 WMS_JWT_KEY 和 MCP_ACCESS_TOKEN。本机只读演示请在 backend 目录运行 "
                r"powershell -NoProfile -File ..\scripts\start-lab.ps1，打开 http://127.0.0.1:8010/"
            )
        async with runtime_factory(settings) as runtime:
            app.state.runtime = runtime
            try:
                yield
            finally:
                del app.state.runtime
    return lifespan
