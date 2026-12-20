"""区分今日吞吐信号和历史风险，只通过当前仓授权的读取器取证。"""
from dataclasses import dataclass
from typing import Callable

from ...agent.daily import overview
from ...models.diagnosis import FOLLOW_UP_READS, FollowUp, TODAY_RECEIPTS
from ...agent.documents import analyze


@dataclass(frozen=True)
class WarehouseOperationSubAgent:
    read: Callable
    warehouse: str
    permissions: tuple

    async def analyze(self):
        facts, signals = {}, []
        result = await overview(self.read, self.warehouse, self.permissions, signals=signals, facts=facts)
        if not facts:
            return result
        outbound = facts.get("今日出库")
        shortage = facts.get("今日缺货出库")
        flags = list(signals)
        if outbound is None:
            flags.append("unknown_outbound")
        elif outbound == 0:
            flags.append("no_outbound")
        else:
            flags.append(FOLLOW_UP_READS[FollowUp.OPEN_OUTBOUND].evidence)
        if facts.get("今日入库"):
            flags.append(TODAY_RECEIPTS)
        if facts.get("今日入库") and facts.get("未完成入库"):
            flags.append(FOLLOW_UP_READS[FollowUp.OPEN_INBOUND].evidence)
        if shortage:
            flags.append("today_shortage")
        if facts.get("超期预占"):
            flags.append("overdue_hold")
        result["evidence"] = {"source": "WMS", "flags": flags, "signals": signals}
        return result

    @staticmethod
    def propose(flags, outbound, inbound=False):
        """运营侧根据授权证据提出核查方向，不使用任何模拟设备状态。"""
        findings = []
        if outbound:
            if "no_outbound" in flags:
                findings.append("今日未查到出库单据行，无法计算出库效率变化。")
            elif "unknown_outbound" in flags:
                findings.append("今日出库数据缺失，不能将缺失视为零。")
            if "today_shortage" in flags:
                findings.append("今日有缺货出库记录，建议先区分等料和设备等待。")
            elif "shortage" in flags:
                findings.append("存在未结缺货记录，需先核实与今日出库的关联。")
        if inbound and "receiving" in flags:
            findings.append("存在未完成入库记录，需核实到货及上架进度，未完成不代表超期。")
        if "overdue_hold" in flags:
            findings.append("有超期预占待核对，不能假设已释放或直接计入可用量。")
        requested = {FollowUp.OPEN_OUTBOUND: outbound, FollowUp.OPEN_INBOUND: inbound}
        allowed = [action for action, spec in FOLLOW_UP_READS.items()
                   if requested[action] and spec.evidence in flags]
        return findings, allowed

    async def investigate(self, task):
        # 调用方只能提交白名单任务，不接受模型生成的查询参数。
        spec = FOLLOW_UP_READS[task]
        question = f"今日未完成的{spec.direction}订单"
        from http import HTTPStatus
        totals = []
        temporary = False

        async def read_today(kind, filters):
            if kind != spec.kind or filters.get("state") != "UNFINISHED":
                raise ValueError("补查范围与已选目标不一致")
            nonlocal temporary
            try:
                reply = await self.read(kind, filters)
            except (TimeoutError, ConnectionError):
                temporary = True
                raise
            if reply.get("success") is False and reply.get("status") in (
                    HTTPStatus.SERVICE_UNAVAILABLE, HTTPStatus.GATEWAY_TIMEOUT):
                temporary = True
            data = reply.get("data") or {}
            if reply.get("success") is True:
                total = data.get("total")
                if (data.get("day") != filters.get("from") or data.get("warehouse") != self.warehouse
                        or type(total) is not int or total < 0 or not isinstance(data.get("rows"), list)
                        or len(data["rows"]) > total or bool(data["rows"]) != bool(total)):
                    raise ValueError("补查证据不属于本次查询范围")
                totals.append(total)
            return reply

        result, _ = await analyze(question, read_today, self.warehouse)
        if temporary and result["status"] == "FAILED":
            result["temporary"] = True
        if result["status"] == "SUCCESS" and totals:
            result["backlog"] = bool(totals[0])
            result["answer"] += (f"\n存在{spec.label}行，应先核对{spec.check}各段等待时间，不能据此判定已延误。"
                                 if totals[0] else f"\n本次未发现{spec.label}行，仍需实际作业耗时才能判断效率。")
        return result
