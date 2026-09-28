from fastapi import Request
from wms_agent.apps.warehouse.models.request_context import RequestContext
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.apps.warehouse.workflows.freeze_inventory.service import FreezeWorkflowService


def get_agent_service(request: Request) -> AgentService:
    """HTTP 层获取运行时的唯一入口，无模块全局服务实例。"""
    return request.app.state.runtime.warehouse.agent_service


def get_freeze_service(request: Request) -> FreezeWorkflowService:
    return request.app.state.runtime.warehouse.freeze_workflow_service


def get_request_context(request: Request) -> RequestContext | None:
    """只接收服务器认证/Session 层建立的上下文，不信任客户端身份声明。"""
    context = getattr(request.state, "request_context", None)
    return context if isinstance(context, RequestContext) else None
