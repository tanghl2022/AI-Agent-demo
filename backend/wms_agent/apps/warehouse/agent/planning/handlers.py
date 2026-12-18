"""只读任务处理器工厂。仅绑定依赖，不发起预查询。"""
import asyncio
import re
from functools import partial

from ...subagents.device_analysis.agent import DeviceAnalysisSubAgent
from ...subagents.warehouse_operation.agent import WarehouseOperationSubAgent
from ..documents import analyze
from ..capabilities.catalog import bind_tools, BUILTINS
from ..order_inquiry import MATERIAL
from .routing import order_filter
from .order_scope import clause, ORDER_NAMES, MATERIAL_ORDERS
from ...models.diagnosis import DeviceGoal, FOLLOW_UP_READS


def create_handlers(text, access, who, documents, signals, gate, unfinished=(), scopes=None):
    """每次请求独立绑定已授权的读取器，注册表不缓存身份或结果。"""
    def operations():
        return WarehouseOperationSubAgent(documents, who["warehouse"], tuple(who.get("permissions", ())))

    async def warehouse():
        result = await operations().analyze()
        signals.extend(result.get("evidence", {}).get("signals", []))
        return result

    async def device(goal):
        async with gate:
            return await DeviceAnalysisSubAgent(access.devices).analyze(text, goal)

    async def unfinished_orders(action):
        return await operations().investigate(action)

    async def document(key, arg, instance=None):
        scope = text
        if key in ORDER_NAMES:
            # 物料可能只修饰最后一个目标，禁止把后置编码套用到前面的全仓单据。
            label = ORDER_NAMES[key]
            task = instance or key
            alias = "收货" if key == "receipts" else "发货"
            target = (scopes or {}).get(task, label if label in text else alias)
            scope = clause(text, target)
            if "该物料" in scope or "它的" in scope:
                scope = text
            status = order_filter(scope, key)
            if task in (scopes or {}) and not status:
                status = order_filter(label + "订单 " + scope, key)
            if instance and not MATERIAL.search(scope):
                raise ValueError("缺少物料范围")
            if task in unfinished and status.strip() == "已完成":
                return dict(status="CLARIFICATION_REQUIRED", answer="订单状态条件有冲突，请确认要查询的状态。")
            # 缺货是用户明确给出的更细筛选，优先于模型的通用未完成标记。
            arg += status or (" 未完成" if task in unfinished else "")
        material = MATERIAL.search(scope)
        if material:
            arg += " " + material[0]
        if key == "holds" and re.search("超期|逾期", text):
            arg += " 超期"
        result, _ = await analyze(arg, documents, who["warehouse"])
        return result

    async def stock():
        codes = set(MATERIAL.findall(text))
        observe = getattr(access.investigation, "stock_observation", None)
        if len(codes) == 1 and observe:
            async with gate:
                return await observe(next(iter(codes)))
        return await inventory(lambda: access.investigation.stock)

    async def inventory(reader_factory):
        reader = reader_factory()
        codes = list(dict.fromkeys(MATERIAL.findall(text)))

        async def lookup(code):
            async with gate:
                value = await reader(code)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("缺少有效物料证据")
                return value

        replies = await asyncio.gather(*(lookup(code) for code in codes), return_exceptions=True)
        valid = sum(isinstance(r, str) for r in replies)
        lines = [r if isinstance(r, str) else code+" 未取得数据。" for code,r in zip(codes, replies)]
        return dict(status="SUCCESS" if valid == len(codes) else "PARTIAL" if valid else "FAILED",
                    answer="\n".join(lines))

    async def execute(tool):
        async with gate:
            return await tool.invoke()

    async def builtin(key):
        # 注册所有内建处理器，执行时再校验本轮的身份和读取器。
        tool = BUILTINS[key].bind(text, access, who)
        if tool is None:
            raise PermissionError("当前请求未绑定该能力")
        return await execute(tool)

    handlers = {
        **{key: partial(builtin, key) for key in BUILTINS},
        "warehouse": warehouse,
        **{action: partial(unfinished_orders, action) for action in FOLLOW_UP_READS
           if action in (scopes or {})},
        **{goal.value: partial(device, goal) for goal in DeviceGoal},
        **{key: partial(document, key, f"今日{name}订单") for key, name in ORDER_NAMES.items()},
        **{task: partial(document, key, f"今日{ORDER_NAMES[key]}订单", task)
           for key, task in MATERIAL_ORDERS.items() if task in (scopes or {})},
        "holds": partial(document, "holds", "预占明细"),
        "stock": stock,
        "locations": partial(inventory, lambda: access.investigation.locations),
    }

    # 已批准的动态读取器与内建任务使用同一调用签名，禁止覆盖内建处理器。
    if access:
        for key, tool in bind_tools(text, access, who).items():
            handlers.setdefault(key, partial(execute, tool))
    return handlers
