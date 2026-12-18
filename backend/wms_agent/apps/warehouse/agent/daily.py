"""Current warehouse only. Keep today's activity separate from carry-over risks."""
import asyncio
import re
from datetime import date
from .investigation import specialist


def supported_scope(text):
    return not re.search(
        r"[a-zA-Z0-9]|昨|明天|明日|前天|后天|周|月|季度|年|近期|最近|过去|近.{1,3}天|历史|对比|比较|预测|未来"
        r"|所有仓|各仓|跨仓|全部仓|多仓|其他仓|其它仓|别的仓|全公司|分仓|每个仓|全[部国]的?仓|[一二三四五六七八九十]号仓"
        r"|提交|执行|释放|冻结|解冻|过账|扣减|审批|确认|移库|调整|制度|流程|物料|单号|批次|订单|预占|模拟", text)


def matches(text):
    if not supported_scope(text):
        return False
    today = re.search("今天|今日|当天|本日", text)
    warehouse = re.search("仓库|本仓|当前仓|全仓|仓储|库房", text)
    overview = re.search("运行|运营|运转|情况|概况|概览|怎么样|重点关注|风险|异常|日报|作业分析|不对劲", text)
    priority = re.fullmatch(
        r"(?:我)?(?:今天|今日|刚上班|刚接班)[，, ]*(?:先)?(?:帮我)?(?:看看)?"
        r"(?:有(?:什么|哪些)|有什么事情|有哪些事情|有什么事|有哪些事|我)?"
        r"(?:需要我|需要|应该|该|要)?(?:先|优先)?"
        r"(?:急事|要紧的事|操心|处理|重点关注|关注|看什么|看哪些)"
        r"(?:的|的问题|什么|哪些事|吗|呢)?[？?。！!]*", text.strip())
    return bool((today and warehouse and overview) or priority)


def overview_checks(today, permissions):
    """概览的唯一查询清单。只按当前用户授权纳入调拨项。"""
    day = {"from":today, "to":today}
    checks = [
        ("今日入库","receipts",day),
        ("今日出库","shipments",day),
        ("今日缺货出库","shipments",{**day,"state":"SHORT"}),
        ("今日盘点差异","counts",day),
        ("未完成入库","receipts",{"state":"UNFINISHED"}),
        ("缺货出库","shipments",{"state":"SHORT"}),
        ("超期预占","holds",{"state":"OVERDUE"}),
    ]
    if set(permissions).intersection({"transfer:request","transfer:approve"}):
        checks.append(("待执行调拨","transferlog",{"state":"OUTSTANDING"}))

    return checks


async def overview(reader, warehouse, permissions, *, signals=None, facts=None):
    today = date.today().isoformat()
    checks = overview_checks(today, permissions)
    batch = getattr(reader, "__dict__", {}).get("overview_batch")
    if batch:
        items = await batch(checks)
        lookup = {(kind,tuple(sorted(filters.items()))):item
                  for (_,kind,filters),item in zip(checks,items,strict=True)}

        async def reader(kind, filters):
            return lookup[(kind,tuple(sorted(filters.items())))]

    async def check(label, kind, filters):
        reply = await specialist(label,reader(kind,dict(filters)))
        data = reply["data"]
        if (reply.get("success") is not True or data["warehouse"]!=warehouse or data["day"]!=today
                or type(data["total"]) is not int or data["total"]<0
                or not isinstance(data["rows"],list) or len(data["rows"])!=min(20,data["total"])):
            raise ValueError()
        examples = [f"{r['doc']} / {r['material']} · {r['evidence']}" for r in data["rows"][:2]]
        return data["total"], examples

    results = await asyncio.gather(*(check(*c) for c in checks),return_exceptions=True)
    values = {c[0]:r for c,r in zip(checks,results) if isinstance(r,tuple)}
    missing = [c[0] for c in checks if c[0] not in values]
    if facts is not None:
        facts.update({name: value[0] for name, value in values.items()})
    if not values:
        return dict(intent="OPERATIONS",status="FAILED",answer="今日作业数据暂不可用，请检查仓库授权和数据同步。")
    lines = [f"**{warehouse} · {today} 仓库运行概览**","今日业务日记录（按单据物料行统计）"]
    for name,_,_ in checks[:4]:
        if name in values:
            lines.append(f"- {name} {values[name][0]} 行")
    if all(values.get(k,(None,))[0]==0 for k in ("今日入库","今日出库")):
        lines.append("今日未查到收发订单行，建议先核对接单和同步情况。")
    lines.append("\n**重点关注**（除今日盘点外，含历史未结记录）")
    actions = {"缺货出库":"核查可用量与本单预占，优先确认交期",
               "超期预占":"核对原订单是否仍需保留预占",
               "今日盘点差异":"核对同库位流水和实盘记录",
               "待执行调拨":"核实来源仓与目标箱格",
               "未完成入库":"核对到货及上架进度，未完成不一定超期"}
    for name,action in actions.items():
        total,examples=values.get(name,(0,[]))
        if total:
            lines.append(f"- **{name} {total} 行**，{action}。")
            lines.extend(f"  - {example}" for example in examples)
    if signals is not None:
        for label, flag in [("缺货出库","shortage"),("今日盘点差异","counts"),("未完成入库","receiving")]:
            if values.get(label,(0,))[0]:
                signals.append(flag)
    if not any(values.get(k,(0,))[0] for k in actions):
        lines.append("已返回的检查项中未发现上述待处理记录。")
    if missing:
        lines.append("未取得数据："+"、".join(missing)+"，不计为零。")
    lines.append("来源为当前仓授权单据，每项最多列两条。今日缺货行包含在出库行内，各风险可能重叠。")
    return dict(intent="OPERATIONS",status="PARTIAL" if missing else "SUCCESS",answer="\n".join(lines))
