from ..state.agent_intent import StockQueryFocus as Focus
from ...models.query import StockQueryResult


FIELDS = {
    Focus.TOTAL_QTY: ("总库存", "total_qty", "totalQty"),
    Focus.RESERVED_QTY: ("预占", "reserved_qty", "reservedQty"),
    Focus.FROZEN_QTY: ("冻结", "frozen_qty", "frozenQty"),
    Focus.AVAILABLE_QTY: ("可用库存", "available_qty", "availableQty"),
}


def render_stock(result: StockQueryResult, focus):
    selected = list(dict.fromkeys(key for key in focus if key in FIELDS)) or list(FIELDS)
    parts = []
    fields = []
    for key in selected:
        label, field, _ = FIELDS[key]
        parts.append(f"{label} {getattr(result, field)}")
        fields.append(field)
    raw = {alias: getattr(result, field) for _, field, alias in FIELDS.values()}
    return f"物料 {result.material_code}：" + "，".join(parts) + "。", {**raw, "renderedFields": fields}
