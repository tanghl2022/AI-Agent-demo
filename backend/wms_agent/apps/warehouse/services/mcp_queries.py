"""Fixed read capabilities use the same validated tools as the analysis agent."""
from ..ports.errors import query_error
from ..models.query import LocationQueryItem, LocationQueryResult, StockQueryResult


class McpQueries:
    def __init__(self, tools):
        self.tools = {tool.name: tool for tool in tools}

    async def read(self, name, code, subject):
        result = await self.tools[name].ainvoke({"material_code": code})
        if result.get("success") is not True:
            error = result["error"]["code"]
            category = {"INVENTORY_NOT_FOUND": "NOT_FOUND", "NOT_FOUND": "QUERY_FAILED",
                        "MCP_TIMEOUT": "UPSTREAM_TIMEOUT", "MCP_UNAVAILABLE": "UPSTREAM_UNAVAILABLE",
                        "UPSTREAM_ERROR": "UPSTREAM_UNAVAILABLE"}.get(error, error)
            raise query_error(category, subject)
        return result["data"]

    async def query_stock(self, material_code):
        data = await self.read("wms_query_stock", material_code, "库存")
        return StockQueryResult(**data)

    async def query_locations(self, material_code):
        data = await self.read("wms_query_locations", material_code, "库位")
        return LocationQueryResult(data["material_code"], [LocationQueryItem(**row) for row in data["locations"]])
