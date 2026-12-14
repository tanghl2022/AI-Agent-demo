from .common import query_node


def render(result, _focus):
    details = "、".join(
        f"{item.location_code}（数量：{item.quantity if item.quantity is not None else '未知'}）"
        for item in result.locations
    )
    text = f"当前库位：{details}" if details else "当前未查询到库位信息。"
    return f"物料 {result.material_code} {text}", {}


def create_query_location_node(capability):
    return query_node("query_location", capability, render)
