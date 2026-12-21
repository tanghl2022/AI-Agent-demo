"""Route document questions. All quantities, states and evidence are supplied by Java."""
from datetime import date, timedelta
import re
from .investigation import specialist

LABELS = {"handovers":"交接记录","jobs":"仓内作业明细","receipts":"入库订单","shipments":"出库订单","holds":"库存预占",
          "batches":"批次追溯","transferlog":"调拨单","counts":"盘点差异"}
STATES = {"OPEN":"未完成","DONE":"已完成","SHORT":"库存不足","HELD":"预占中","RELEASED":"已释放",
          "PENDING":"历史待处理","APPROVED":"已建单","CANCELLED":"已撤销","REJECTED":"已驳回","READY":"待执行","CLUE":"有同期流水",
          "UNKNOWN":"证据不足","IN":"入库","OUT":"出库","MOVE":"移库","CURRENT":"当前分格","SNAPSHOT":"批次快照"}
WRITE = re.compile(r"(?:帮我|请|立即|直接|执行|提交|申请|确认|批准|同意|驳回|拒绝|发起|创建|取消)(?:.*?)(?:预占|释放|盘点|冻结|扣减|删减|调整库存|出库|入库|移库|过账|调拨|审批)|^(?:释放预占|预占库存|批准|驳回|过账|扣减|删减|冻结|解冻|审批|移库|执行调拨)")
TOKEN = r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}"


HANDOVER_REQUEST = re.compile(
    rf"(?:请|帮我)?(?:核对|查询|查看|查一下)?(?:本仓)?(?:单号|订单|单据)\s*[:：]?\s*"
    rf"(?P<doc>{TOKEN})\s*(?:的)?交接(?:记录|凭证|双方|明细|情况)[。？！?]?"
)

JOB_REQUEST = re.compile(
    rf"(?:请|帮我)?(?:查一下|查询|查看|追踪|追溯)?(?:本仓)?(?P<key>单号|订单|入库单|出库单|箱号|作业编号|作业号)"
    rf"\s*[:：]?\s*(?P<value>{TOKEN})\s*(?:的)?(?:关联)?(?:仓内)?(?:作业|任务|子任务)(?:明细|记录|详情|进度|流水)?[。？！?]?"
)


def job_filters(text):
    """仅从明确的原文标识绑定作业查询，不沿用上一轮的物料或仓库。"""
    text = text.strip()
    match = JOB_REQUEST.fullmatch(text) or re.fullmatch(
        rf"(?:请|帮我)?(?:查询|查看|追踪)?(?P<key>作业编号|作业号)\s*[:：]?\s*"
        rf"(?P<value>{TOKEN})\s*(?:的)?(?:明细|详情|进度)?[。？！?]?", text)
    if not match:
        return None
    key = match["key"]
    if key in ("作业编号", "作业号"):
        from uuid import UUID
        try:
            return {"jobId": str(UUID(match["value"]))}
        except ValueError:
            return {}
    return {"q" if key == "箱号" else "doc": match["value"]}


def route(text):
    if "盘点" in text and re.search("差异|盘亏|盘盈|盘点单",text):
        return "counts"
    if "调拨单" in text or "调拨申请" in text:
        return "transferlog"
    if re.search("预占|占用", text) and re.search("订单|明细|分摊|哪些单|出库单", text):
        return "holds"
    if re.search("批次|这批|经过哪些库位|流转路径|什么时候入库", text):
        return "batches"
    if re.search("入库订单|入库单|收货单",text):
        return "receipts"
    if re.search("出库订单|出库单|发货单",text):
        return "shipments"
    return None


async def analyze(text, reader, warehouse, previous=""):
    def result(answer, status="SUCCESS", material=""):
        return dict(intent="DOCUMENT_ANALYSIS", status=status, answer=answer), material

    if WRITE.search(text) and not re.search("为什么|为何|没有|未完成|无法|哪些|原因|是否|查询|查看|分析|列出",text):
        return result("助手仅提供只读分析。请由授权人员在业务页面确认操作。", "CLARIFICATION_REQUIRED")
    jobs = job_filters(text)
    if jobs == {}:
        return result("请提供完整的作业编号。", "CLARIFICATION_REQUIRED")
    handover = HANDOVER_REQUEST.fullmatch(text.strip())
    kind = "handovers" if handover else "jobs" if jobs else route(text)
    if not kind:
        return None
    if not (jobs or handover) and re.search(r"上月|本月|上周|本周|前天|最近|近\d+天|\d{4}[-年]|跨仓查询|所有仓|全公司", text):
        return result("当前对话支持当前仓的今天、昨天或全部记录。其他日期请在单据查询页筛选。","CLARIFICATION_REQUIRED")
    filters = {"doc": handover["doc"]} if handover else jobs or {}
    if handover and len(handover["doc"]) > 64:
        return result("请核对单号长度。", "CLARIFICATION_REQUIRED")
    if jobs or handover:
        text = ""
    if "今天" in text or "今日" in text or "昨天" in text:
        day = date.today() - timedelta(days=int("昨天" in text))
        filters.update({"from":str(day),"to":str(day)})
    if kind in ("receipts","shipments"):
        if "缺货" in text or "库存不足" in text or "缺库存" in text:
            filters["state"]="SHORT"
        elif re.search("未完|没有完成|没完成|未收|未发|待收|待发",text):
            filters["state"]="UNFINISHED"
        elif "已完成" in text:
            filters["state"]="DONE"
    if kind=="holds":
        filters["state"]="RELEASED" if "已释放" in text else "HELD"
        if filters["state"]=="HELD" and re.search("超期|逾期",text):
            filters["state"]="SIMULATE" if "超期预占明细模拟测算" in text else "OVERDUE"
    if kind=="batches":
        filters["asc"]=True
    if kind=="transferlog" and re.search("未执行|没.*执行|未完成|待执行",text):
        filters["state"]="OUTSTANDING"
    if kind in ("receipts","shipments","transferlog") and "已撤销" in text:
        filters["state"]="CANCELLED"
    material=""
    lot=re.search(r"批次(?:号|编码)?\s*[:：]?\s*("+TOKEN+")", text)
    if lot:
        filters["lot"]=lot[1]
        text=text[:lot.start()]+" "+text[lot.end():]
    codes=re.findall(r"[A-Za-z][A-Za-z0-9_-]{0,127}",text)
    if any(re.fullmatch(r"WH\d+",c,re.I) and c!=warehouse for c in codes):
        return result("仅分析当前仓，请先切换仓库。","CLARIFICATION_REQUIRED")
    codes=[c for c in codes if c!=warehouse]
    if len(codes)>1:
        return result("请一次指定一个物料或单据编码。","CLARIFICATION_REQUIRED")
    if codes:
        code=codes[0]
        if re.match(r"^(?:IN|OUT|CK|PO|MV)-",code,re.I):
            filters["q"]=code
        elif kind=="batches" and code.startswith("B-"):
            filters["lot"]=code
        else:
            material=code
    elif kind=="transferlog":
        key=re.search(r"(?:调拨单|#)\s*#?\s*(\d+)", text)
        if key:
            filters["doc"]=key[1]
    elif kind=="batches" and not lot and ("这批" in text or "该批" in text):
        material=previous
        if not material:
            return result("请提供物料编码或批次号，例如“追溯批次 B-MAT002”。","CLARIFICATION_REQUIRED")
    if material:
        filters["material"]=material
    try:
        reply=await specialist(LABELS[kind],reader(kind,filters))
        if reply.get("status")==403:
            return result("当前账号没有相应单据权限。","FAILED")
        if handover and reply.get("status") == 503:
            return result("交接数据源尚未就绪，无法核实交接记录。", "FAILED")
        data=reply["data"]
        if reply.get("success") is not True or data["warehouse"]!=warehouse:
            raise ValueError()
        rows=data["rows"]
        if jobs or handover:
            total = data["total"]
            if type(total) is not int or not isinstance(rows, list) or total < len(rows) or bool(rows) != bool(total):
                raise ValueError()
            for row in rows:
                if handover:
                    if row["doc"] != filters["doc"] or row["state"] not in ("inbound", "outbound"):
                        raise ValueError()
                    continue
                if "doc" in jobs and row["order_no"] != jobs["doc"]:
                    raise ValueError()
                if "q" in jobs and jobs["q"] not in (row["box"], row["dest"]):
                    raise ValueError()
                if "jobId" in jobs and row["doc"] != jobs["jobId"]:
                    raise ValueError()
        if kind in {"shipments", "receipts"}:
            expected = filters.get("state")
            if expected == "UNFINISHED" and any(row.get("state") not in {"OPEN","SHORT","UNKNOWN"} for row in rows):
                raise ValueError("订单状态与查询条件不符")
            if expected in {"DONE","SHORT"} and any(row.get("state") != expected for row in rows):
                raise ValueError("返回了范围外的订单")
        if material and any(r["material"]!=material for r in rows):
            raise ValueError()
        if kind=="batches" and len({(r["material"],r["lot"]) for r in rows})>1:
            options="、".join(sorted({r["lot"] for r in rows})[:8])
            return result("找到多个批次，请指定批次号："+options,"CLARIFICATION_REQUIRED",material)
        scope=filters.get("from","全部日期")
        lines=[f"{warehouse} · {LABELS[kind]} · {scope} · 共 {data['total']} 条",data["summary"]]
        if not rows:
            lines.append("未查到符合条件的授权记录，不能据此推断单据已完成。")
        for r in rows:
            if handover:
                direction = "入库" if r["state"] == "inbound" else "出库"
                lines.append(f"{direction} · {r['doc']} · {r['material']} · {r['evidence']}")
                continue
            qty=f"数量 {r['actual']} 件" if r["actual"] is not None else f"申请 {r['planned']} 件"
            if jobs:
                qty = f"作业数量 {r['planned']} 件"
            if kind=="counts":
                qty=f"账面 {r['planned']} 件，实盘 {r['actual']} 件"
            elif kind in ("receipts","shipments"):
                qty=f"计划 {r['planned']} 件，完成 {r['actual']} 件"
            state = STATES.get(r["state"], r["state"])
            if jobs:
                state = {"PENDING": "待处理", "REJECTED": "已驳回或撤回", "DONE": "已完成"}.get(r["state"], state)
            lines.append(f"{r['doc']} · {r['material']} {r['lot']} · {state} · {qty}。{r['evidence']}")
        if data["total"]>len(rows):
            if handover:
                lines.append("交接记录未完整展示，不能据此判断全部交接情况。")
            else:
                lines.append("作业记录展示不完整，请按作业编号核查。" if jobs else "仅展示前 20 条，完整结果请在单据查询页翻页。")
        reply, code = result("\n".join(lines),material=material)
        if kind == "holds" and material and filters.get("state") == "HELD":
            # 超期子集或不完整列表的空结果不能排除当前预占。
            if any(row["state"] == "HELD" for row in rows):
                reply["active_hold"] = True
            elif not rows and data["total"] == 0:
                reply["active_hold"] = False
        if kind in {"shipments", "receipts"}:
            # 仅投影已核验的状态，不向模型披露订单号、数量、证据原文。
            reply["material_bound"] = bool(material)
            reply["policy_scope"] = dict(
                matched=bool(data["total"]), truncated=data["total"] > len(rows),
                states=sorted({STATES.get(row["state"], "证据不足") for row in rows}))
        return reply, code
    except Exception:
        return result("单据证据暂不可用，请核对会话和数据服务。","FAILED")
