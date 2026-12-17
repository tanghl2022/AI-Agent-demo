"""按来源与已审核契约注册适配器。远端 Schema 仅做兼容性核验，不能提供 URL 或身份。"""
from .advice import records_reader
from wms_agent.apps.warehouse.models.records import RECORDS_BINDING, MAX_PAGE, MATERIAL_PATTERN, TOPICS


class RecordsAdapter:
    """库存记录沿用单项查询的只读调用与 Java 会话，参数固定为原文物料和首页。"""

    def __init__(self, settings, name):
        self.read = records_reader(settings, name)

    @staticmethod
    def compatible(schema):
        props = schema.get("properties")
        expected = {"kind": "string", "material": "string", "page": "integer"}
        return (schema.get("type") == "object" and isinstance(props, dict)
                and props.keys() == expected.keys()
                and schema.get("required") in (["kind","material"], ["material","kind"])
                and all(isinstance(props[k], dict) and props[k].get("type") == t
                        for k, t in expected.items())
                and props["page"].get("minimum") == 1
                and props["page"].get("maximum") == MAX_PAGE
                and props["material"].get("pattern") == f"^{MATERIAL_PATTERN}$"
                and props["kind"].get("enum") == list(dict.fromkeys(TOPICS.values())))


ADAPTERS = {("WMS", RECORDS_BINDING): RecordsAdapter}
