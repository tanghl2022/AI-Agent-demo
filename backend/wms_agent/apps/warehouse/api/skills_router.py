"""沿用 AI 管理权限和请求上下文，不接受客户端指定仓库、作者或动作。"""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from wms_agent.apps.skills.publication import Conflict
from wms_agent.security.context import allowed
from .dependencies import get_agent_service, get_request_context
from .dto.chat import ChatRequest

router = APIRouter(prefix="/api/agent")


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str
    revision: int = Field(ge=0)
    body: str


class SkillRequest(ChatRequest):
    message: Literal["list", "publish"]
    payload: dict = Field(default_factory=dict)


@router.post("/skills")
async def manage(body: SkillRequest, response: Response, service=Depends(get_agent_service),
                 context=Depends(get_request_context)):
    if not context or not context.warehouse_id or not allowed("admin:ai"):
        raise HTTPException(403)
    if not service.skills:
        raise HTTPException(503, "未启用业务方法管理")
    scope = (context.tenant_id, context.warehouse_id)
    response.headers["Cache-Control"] = "no-store"
    try:
        if body.message == "list":
            return await service.skills.list_versions(scope)
        edit = Edit.model_validate(body.payload)
        revision = await service.skills.publish(scope, context.user_id, edit.revision, edit.name, edit.body)
        return {"revision": revision}
    except Conflict:
        raise HTTPException(409, "版本已变更，请刷新后重新编辑")
    except ValueError:
        raise HTTPException(400, "请核对方法名称、正文及版本")
    except Exception:
        raise HTTPException(503, "业务方法管理暂不可用")
