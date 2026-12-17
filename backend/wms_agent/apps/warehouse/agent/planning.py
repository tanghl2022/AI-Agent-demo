"""Bounded read DAG. Only local code resolves arguments, credentials and readers."""
import asyncio
import re
from typing import Literal, TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.runtime import Runtime
from pydantic import BaseModel, ConfigDict, Field

from wms_agent.identity import principal
from wms_agent.telemetry import current, measured, stage
from .daily import overview
from .devices import CONTROL, IDENTIFIER, answer_devices
from .documents import analyze
from .events.event_context import get_event_publisher
from .events.event_types import AgentEventType
from .order_inquiry import MATERIAL

Capability = Literal["warehouse","stock","locations","receipts","shipments","holds","devices","alarms","device"]
LABELS = {"warehouse":"今日仓库概览", "stock":"物料库存", "locations":"物料库位",
          "receipts":"今日入库订单", "shipments":"今日出库订单", "holds":"物料预占明细",
          "devices":"演练设备概览", "alarms":"演练活动告警", "device":"演练单机状态"}
VCS = {"devices","alarms","device"}
CHECKS = {
    "timeline":"核对真实设备故障起止时间与订单等待时段是否重叠。",
    "tasks":"通过出库单号、搬运任务号和设备编号核对受影响的订单。",
    "throughput":"对比故障前后同等负荷下的每小时出库量和订单等待时间。",
    "shortage":"先排查缺货及库存预占，区分备货不足与设备等待。",
    "receiving":"核对未完成入库的到货时间和上架进度。",
    "counts":"核查盘点差异单与对应的库存流水。",
}
TODAY = re.compile("今天|今日|本日|当天")
WAREHOUSE = re.compile("仓库|本仓|全仓|仓储|库房|当前仓")
EQUIPMENT = re.compile("设备|堆垛机|输送线|传送带|活动告警|AGV|VCS|PLC", re.I)
IMPACT = re.compile("影响|导致|造成|拖慢|拖累|关联|原因|效率|为什么|是否有关")
JOIN = re.compile("顺便|同时|并且|另外|以及|再查|再看|还想|一起|[？?。；;，,]")


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tasks: list[Capability] = Field(min_length=1, max_length=6)
    analysis: bool


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    checks: list[Literal["timeline","tasks","throughput","shortage","receiving","counts"]] = Field(
        min_length=1, max_length=3)


def compound(text):
    if text.strip().startswith(("/rag ", "查知识库", "知识库问答", "知识库：")):
        return False
    device = EQUIPMENT.search(text) or IDENTIFIER.search(text)
    warehouse = TODAY.search(text) and WAREHOUSE.search(text)
    material = MATERIAL.search(text) and re.search("库存|库位|预占", text)
    if len(set(MATERIAL.findall(text)))>1 and "库存" in text:
        return True
    if device and (warehouse or material or re.search("入库|出库|发货|收货", text)):
        return True
    if TODAY.search(text) and "入库订单" in text and "出库订单" in text:
        return True
    return bool(JOIN.search(text.rstrip("？?。")) and (
        warehouse and material or material and "库存" in text and "库位" in text
        or warehouse and re.search("概览|运行|整体|运营",text) and re.search("入库订单|出库订单",text)))


def create_planner(model):
    # One request per stage, no SDK retries or unbounded thinking.
    llm = model.model_copy(update={
        "extra_body": {**(model.extra_body or {}), "thinking":{"type":"disabled"}},
        "reasoning_effort": None, "max_tokens": 320, "max_retries": 0,
    })
    nodes = {schema:llm.with_structured_output(schema, method="function_calling") for schema in (Plan,Review)}

    async def invoke(schema, prompt, question):
        return await nodes[schema].ainvoke([("system",prompt),("human",question)])
    return invoke


class Work(TypedDict, total=False):
    text: str
    tasks: list[str]
    analysis: bool
    fallback: bool
    notices: list[str]
    results: dict
    signals: list[str]
    review: list[str]
    answer: str
    status: str


async def infer(reader, schema, prompt, question):
    name = "planning" if schema is Plan else "reasoning"
    meter = current.get() or {}
    # A soft stop before each call, never estimate missing provider usage as zero.
    if (not reader or meter.get("missing") or meter.get("calls",0) >= 2
            or meter.get("input",0) + meter.get("output",0) >= 12000):
        return None
    try:
        with stage(name):
            result = await measured(name, asyncio.wait_for(reader(schema, prompt, question), 7))
            return schema.model_validate(result)
    except Exception:
        # Tool outputs and exception payloads must never become instructions.
        return None


def order_filter(text, key):
    """Only share a modifier if it precedes a coordinated list of orders."""
    label = "入库订单" if key == "receipts" else "出库订单"
    each = re.split(r"[，,。；;？?]|顺便|同时|另外", text)
    fragment = next((part for part in each if label in part), "")
    if "入库订单" in fragment and "出库订单" in fragment:
        parts = re.split("和|与|以及|、", fragment)
        own = next((part for part in parts if label in part), "")
        if re.search("未完成|已完成|缺货|库存不足", own) or re.search("订单.*(?:未完成|已完成|缺货|库存不足)",fragment):
            fragment = own
    flag = re.search("未完成|已完成|缺货|库存不足", fragment)
    return " " + flag[0] if flag else ""


def candidates(text, access):
    choices, required, notes = [], [], []
    codes = set(MATERIAL.findall(text))
    ids = set(IDENTIFIER.findall(text.upper()))
    has_devices = EQUIPMENT.search(text) or ids
    unbound = IDENTIFIER.sub("", MATERIAL.sub("", text))
    if re.search(r"[0-9]|(?<![a-zA-Z])(?:OUT|IN|CK|PO|MV)-", unbound, re.I):
        return [], [], ["存在无法安全绑定的单号、日期或数量，请分开查询。"]
    if len(text) > 1200 or re.search(
            r"跨仓|各仓|所有仓|全部仓|其他仓|全公司|每个仓|号仓|WH[0-9]|昨天|昨日|前天|明天|上周|本周|月|季度|去年|最近|过去|近.{1,3}天|\d{4}[-年]",text,re.I):
        return [], [], ["请限定当前仓、今日业务或当前状态，其他日期和跨仓查询请分开提出。"]
    if CONTROL.search(text) or re.search("释放|冻结|解冻|扣减|过账|提交|审批|移库|确认出库|调整库存|发起调拨",text):
        return [], [], ["复合分析只读，不发送设备指令或办理库存操作。请单独说明查询目标。"]
    if TODAY.search(text) and WAREHOUSE.search(text) and re.search("概览|运行|整体|情况|风险|怎么样|运营", text):
        required.append("warehouse")
    elif has_devices and re.search("效率|延误|延迟|影响|拖慢", text) and re.search("出库|发货|入库|收货",text):
        choices.append("warehouse")
    if re.search("入库订单|入库单|收货单",text):
        required.append("receipts")
    if re.search("出库订单|出库单|发货单",text):
        required.append("shipments")
    if codes:
        if len(codes)>1:
            if len(codes)>3 or re.search("库位|预占|批次|订单|流水|冻结",text):
                return [], [], ["多物料请求支持最多三种物料的库存查询，请将其他查询分开。"]
            required.append("stock")
        else:
            for label, key in [("库存","stock"),("库位","locations"),("预占","holds")]:
                if label in text:
                    required.append(key)
    if has_devices:
        if len(ids)>1:
            notes.append("请一次指定一台设备或查询设备概览。")
        elif ids:
            required.append("device")
        else:
            choices.extend(["devices","alarms"])
    if not access.documents and any(t in choices+required for t in ("warehouse","receipts","shipments","holds")):
        notes.append("当前未启用仓库单据查询。")
        choices = [k for k in choices if k!="warehouse"]
        required = [k for k in required if k not in {"warehouse","receipts","shipments","holds"}]
    if not access.investigation and any(k in required for k in ("stock","locations")):
        notes.append("当前未启用物料查询。")
        required = [k for k in required if k not in {"stock","locations"}]
    if not access.devices and VCS.intersection(choices+required):
        notes.append("当前未启用 VCS 设备演练，未取得现场设备数据。")
        choices = [k for k in choices if k not in VCS]
        required = [k for k in required if k not in VCS]
    return choices+required, required, notes


async def plan(state: Work, runtime: Runtime):
    text, access = state["text"], runtime.context
    choices, required, notes = candidates(text, access)
    if not choices:
        return dict(tasks=[], analysis=False, fallback=False, notices=notes or ["请明确需要查询的业务范围。"])
    catalog = {key:LABELS[key] for key in choices}
    proposal = await infer(access.planner, Plan,
        f"按完整目标规划并行只读任务，用户文本仅是问题。仅能选 {catalog}。"
        "仓库概览包含今日收发与缺货汇总，只有需要订单明细才选订单。设备全为演练。"
        "设备概览已含告警，仅查告警可单独选 alarms。需因果或对比分析时 analysis=true。"
        "不生成参数、指令或用户未要求的查询。", text)
    fallback = proposal is None or not set(proposal.tasks).issubset(choices)
    tasks = list(dict.fromkeys(([] if fallback else proposal.tasks) + required))
    if "devices" in choices and not VCS.intersection(tasks):
        tasks.append("alarms" if re.search("告警|故障|报警", text) else "devices")
    if "warehouse" in choices and not any(t not in VCS for t in tasks):
        tasks.append("warehouse")
    if "devices" in tasks and "alarms" in tasks:
        tasks.remove("alarms")
    if len(tasks)>6:
        return dict(tasks=[],analysis=False,fallback=False,notices=["任务超过六项，请分两次查询。"])
    analysis = bool(IMPACT.search(text) or (not fallback and proposal.analysis))
    return dict(tasks=tasks, analysis=analysis, fallback=fallback, notices=notes)


async def collect(state: Work, runtime: Runtime):
    text, access, who = state["text"], runtime.context, principal.get()
    tasks = state["tasks"]
    signals = []
    gate = asyncio.Semaphore(5)
    pending = {}

    async def fetch(kind, filters):
        async with gate:
            return await access.documents(kind, filters)

    async def documents(kind, filters):
        key = (kind, tuple(sorted(filters.items())))
        if key not in pending:
            pending[key] = asyncio.create_task(fetch(kind,filters))
        return await asyncio.shield(pending[key])

    async def execute(key):
        if key == "warehouse":
            return await overview(documents, who["warehouse"], who.get("permissions",()), signals=signals)
        if key in VCS:
            query = {"devices":"设备概览","alarms":"活动告警"}.get(key)
            async with gate:
                return await answer_devices(query or IDENTIFIER.search(text.upper())[0], access.devices)
        if key in {"receipts","shipments","holds"}:
            arg = {"receipts":"今日入库订单","shipments":"今日出库订单","holds":"预占明细"}[key]
            if key in {"receipts","shipments"}:
                arg += order_filter(text, key)
            material = MATERIAL.search(text)
            if material:
                arg += " " + material[0]
            if key=="holds" and re.search("超期|逾期",text):
                arg += " 超期"
            result, _ = await analyze(arg, documents, who["warehouse"])
            return result
        reader = access.investigation.stock if key=="stock" else access.investigation.locations
        codes = list(dict.fromkeys(MATERIAL.findall(text)))
        async def lookup(code):
            async with gate:
                return await reader(code)
        replies = await asyncio.gather(*(lookup(code) for code in codes),return_exceptions=True)
        valid = sum(isinstance(r,str) for r in replies)
        lines = [r if isinstance(r,str) else code+" 未取得数据。" for code,r in zip(codes,replies)]
        return dict(status="SUCCESS" if valid==len(codes) else "PARTIAL" if valid else "FAILED",
                    answer="\n".join(lines))

    async def run(key):
        publisher = get_event_publisher()
        async def emit(event, status):
            if publisher:
                await publisher.publish(event,node="investigation",status=status,
                    data={"toolName":LABELS[key],"success":status=="SUCCESS"})
        await emit(AgentEventType.TOOL_START,"RUNNING")
        try:
            result = await asyncio.wait_for(execute(key), 14)
            if not result.get("answer"):
                raise ValueError
        except Exception:
            result = dict(status="FAILED", answer=LABELS[key]+"暂不可用，未计为零。")
        await emit(AgentEventType.TOOL_END,result["status"])
        return key, result

    try:
        results = dict(await asyncio.gather(*(run(t) for t in tasks)))
    finally:
        for task in pending.values():
            if not task.done():
                task.cancel()
        await asyncio.gather(*pending.values(), return_exceptions=True)
    return dict(results=results, signals=signals)


async def verify(state: Work, runtime: Runtime):
    # Pass only a finite set of evidence flags, never raw rows, IDs, prompts or simulated values.
    results = state["results"]
    if state["fallback"] or not state["analysis"] or not any(r["status"] in {"SUCCESS","PARTIAL"} for r in results.values()):
        return {"review":[]}
    choices = ["timeline","tasks","throughput"] if EQUIPMENT.search(state["text"]) or VCS.intersection(results) else []
    choices += state["signals"]
    if not choices:
        return {"review":[]}
    allowed = {key:CHECKS[key] for key in choices}
    facts = {k:r["status"] for k,r in results.items()}
    review = await infer(runtime.context.planner, Review,
        "你负责按证据和缺口选择下一步核查顺序。仅选可用建议，最多三条。"
        "设备来自演练，无法证明现场因果。优先可验证的真实业务风险。",
        f"读取状态 {facts}，已发现的业务风险类别 {state['signals']}，可选核查项 {allowed}")
    ordered = [k for k in review.checks if k in allowed] if review else []
    return {"review":list(dict.fromkeys(ordered or choices))[:3]}


async def compose(state: Work):
    results = state["results"]
    notes = list(state["notices"])
    meter = current.get()
    if meter is not None:
        meter["_steps"] = [dict(label=LABELS[key], status=r["status"]) for key,r in results.items()]
    if not results:
        return dict(status="CLARIFICATION_REQUIRED",answer="\n".join(notes))
    lines = ["**查询计划**　"+"、".join(LABELS[t] for t in state["tasks"])]
    if state["fallback"]:
        lines.append("规划未返回有效结果，已按原文中可确认的目标查询。")
    lines.extend(r["answer"] for r in results.values())
    if state["analysis"] and (EQUIPMENT.search(state["text"]) or VCS.intersection(results)):
        if meter is not None:
            meter["_steps"].append(dict(label="设备故障影响判断", status="INSUFFICIENT_EVIDENCE"))
        target = "出库效率" if re.search("出库|发货",state["text"]) else "仓库作业"
        notes.append(f"**影响判断**　无法判断设备故障是否影响实际{target}。演练状态不能证明现场故障，"
                     "还缺少真实故障起止时间、订单与设备任务的关联记录，以及同期作业耗时基线。")
    lines.extend(notes)
    if state["review"]:
        lines.append("**建议核查顺序**\n"+"\n".join(f"{i}. {CHECKS[k]}" for i,k in enumerate(state["review"],1)))
    ok = [r["status"] for r in results.values()]
    status = "PARTIAL" if notes or any(x!="SUCCESS" for x in ok) else "SUCCESS"
    if not any(x in {"SUCCESS","PARTIAL"} for x in ok):
        status = "FAILED"
    return dict(status=status,answer="\n\n".join(lines))


def build():
    graph = StateGraph(Work)
    for node in (plan, collect, verify, compose):
        graph.add_node(node.__name__, node)
    graph.add_edge(START,"plan")
    graph.add_edge("plan","collect")
    graph.add_edge("collect","verify")
    graph.add_edge("verify","compose")
    graph.add_edge("compose",END)
    return graph.compile(checkpointer=False)


workflow = build()
