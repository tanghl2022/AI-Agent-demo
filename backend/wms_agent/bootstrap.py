"""唯一的跨模块组合根：技术资源 → 外部系统 → 业务应用。"""
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from wms_agent.config import Settings
from wms_agent.infrastructure.container import create_infrastructure_container
from wms_agent.integrations.wms.container import create_wms_integration
from wms_agent.apps.warehouse.container import WarehouseContainer, create_warehouse_container
from wms_agent.apps.warehouse.audit.approval_audit_repository import ApprovalAuditRepository
from wms_agent.apps.warehouse.audit.approval_audit_service import ApprovalAuditService
from wms_agent.integrations.mcp.client import discover_wms_tools
from wms_agent.integrations.mcp.advice import advice_reader


@dataclass(frozen=True, slots=True)
class ApplicationRuntime:
    warehouse: WarehouseContainer


@asynccontextmanager
async def create_runtime(settings: Settings) -> AsyncIterator[ApplicationRuntime]:
    async with AsyncExitStack() as stack:
        analysis_tools = await discover_wms_tools(settings.mcp) if settings.inventory_tool_source == "mcp" else None
        infrastructure = await stack.enter_async_context(create_infrastructure_container(settings))
        wms = await stack.enter_async_context(create_wms_integration(settings.wms))
        audit = ApprovalAuditService(ApprovalAuditRepository(infrastructure.audit_pool))
        from .integrations.mcp.proposal import ProposalService
        warehouse = create_warehouse_container(
            proposal_service=ProposalService(settings),
            inventory_client=wms.inventory_client, location_client=wms.location_client,
            chat_model=infrastructure.chat_model, checkpointer=infrastructure.checkpointer, audit_service=audit,
            analysis_tools=analysis_tools,
        )
        if analysis_tools:
            from .knowledge import Index
            from .apps.warehouse.agent.investigation import Investigation
            from .apps.warehouse.services.mcp_queries import McpQueries
            warehouse.agent_service.investigation = Investigation(Index(settings.knowledge_manifest), McpQueries(analysis_tools))
        if analysis_tools and settings.mcp.token:
            warehouse.agent_service.advice_reader = advice_reader(settings.mcp)
            warehouse.agent_service.advice_scope = (settings.advice_tenant, settings.advice_warehouse)
        yield ApplicationRuntime(warehouse)


RuntimeFactory = Callable[[Settings], AbstractAsyncContextManager[ApplicationRuntime]]


def create_lifespan(settings: Settings, runtime_factory: RuntimeFactory):
    @asynccontextmanager
    async def lifespan(app):
        if runtime_factory is create_runtime and settings.app_env == "production" and not settings.jwt_key:
            raise ValueError("生产环境必须配置 WMS_JWT_KEY")
        async with runtime_factory(settings) as runtime:
            app.state.runtime = runtime
            try:
                yield
            finally:
                del app.state.runtime
    return lifespan
