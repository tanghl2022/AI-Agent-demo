from typing import Literal
import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Device(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=64)
    id: str = Field(pattern="^(ST|CV|AGV)[0-9]{2}$")
    type: Literal["STACKER", "CONVEYOR", "AGV"]
    state: Literal["RUNNING", "IDLE", "ALARM", "OFFLINE"]
    mode: Literal["AUTO", "MANUAL", "UNKNOWN"]
    position: str = Field(pattern="^[A-Z0-9-]*$")
    task: str = Field(pattern="^(SIM-[0-9]+)?$")
    alarm: str = Field(pattern="^(E[0-9]+)?$")
    collectedAt: AwareDatetime


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    simulation: Literal[True]
    warehouse: Literal["VCS-DEMO"]
    devices: list[Device] = Field(max_length=100)


async def fetch(http, *, device_id=None, alarms=False):
    path = "alarms" if alarms else "devices"
    if device_id:
        path += "/" + device_id
    try:
        response = await http.get(path)
        if response.status_code != 200:
            return {"success": False, "status": response.status_code}
        data = Snapshot.model_validate_json(response.content, strict=True)
        ids = [item.id for item in data.devices]
        if len(ids) != len(set(ids)) or (device_id and ids != [device_id]):
            raise ValueError
        if alarms and any(not item.alarm for item in data.devices):
            raise ValueError
        return {"success": True, "data": data.model_dump(mode="json")}
    except httpx.HTTPError:
        return {"success": False, "error": "UPSTREAM_UNAVAILABLE"}
    except ValueError:
        return {"success": False, "error": "INVALID_RESPONSE"}
