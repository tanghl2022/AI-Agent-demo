from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool
from .dependencies import get_freeze_service
from wms_agent.apps.warehouse.workflows.freeze_inventory.service import FreezeWorkflowService

router = APIRouter(prefix="/api/workflow/freeze", tags=["Warehouse Freeze Workflow"])


class FreezeInventoryStartRequest(BaseModel):
    threadId: str = Field(min_length=1)
    materialCode: str = Field(min_length=1)
    quantity: int = Field(gt=0, strict=True, le=2147483647)


class FreezeInventoryResumeRequest(BaseModel):
    threadId: str = Field(min_length=1)
    approved: StrictBool
    approverId: str | None = Field(default=None, min_length=1, max_length=64)
    remark: str = Field(default="", max_length=1000)


@router.post("/start")
async def start_freeze_inventory(body: FreezeInventoryStartRequest,
                                 service: FreezeWorkflowService = Depends(get_freeze_service)):
    try:
        return await service.start(thread_id=body.threadId, material_code=body.materialCode, quantity=body.quantity)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/resume")
async def resume_freeze_inventory(body: FreezeInventoryResumeRequest,
                                  service: FreezeWorkflowService = Depends(get_freeze_service)):
    try:
        from wms_agent.security.context import principal
        actor = body.approverId or (principal.get() or {}).get("sub")
        if not actor:
            raise ValueError("缺少审批人")
        return await service.resume(thread_id=body.threadId, approved=body.approved,
                                    approver_id=actor, remark=body.remark)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/proposal/{identifier}")
async def inspect_proposal(identifier: str, service=Depends(get_freeze_service)):
    if not hasattr(service, "send"):
        raise HTTPException(403)
    return await service.send("inspect", identifier)
