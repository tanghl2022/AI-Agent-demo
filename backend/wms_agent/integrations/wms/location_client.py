from .read_response import read_inventory, quantity
import httpx
from wms_agent.apps.warehouse.models.query import LocationQueryItem, LocationQueryResult
from wms_agent.apps.warehouse.ports.errors import query_error


class WmsLocationClient:
    """借用模块共享的 HTTP 客户端，不自行创建或关闭连接。"""

    def __init__(self, http_client: httpx.AsyncClient):
        self.http_client = http_client

    async def query_locations(self, material_code: str) -> LocationQueryResult:
        data = await read_inventory(self.http_client, material_code, locations=True)
        locations = []
        try:
            if not isinstance(data.get("locations"), list):
                raise ValueError()
            for item in data["locations"]:
                if isinstance(item, str):
                    item = {"locationCode": item}
                if not isinstance(item, dict):
                    raise ValueError()
                code = item.get("locationCode") or item.get("location_code")
                if not isinstance(code, str) or not code.strip():
                    raise ValueError()
                qty = item.get("quantity")
                locations.append(LocationQueryItem(code, None if qty is None else quantity(qty)))
            return LocationQueryResult(material_code, locations)
        except ValueError as exc:
            raise query_error("INVALID_RESPONSE", "库位") from exc
