"""Explicit demo-only questions. No real inventory attribution or device commands."""
from datetime import datetime, timezone, timedelta
import re

LABEL = "【VCS-DEMO 设备演练 · 非现场数据】"
TYPE = {"STACKER":"堆垛机", "CONVEYOR":"输送线", "AGV":"AGV"}
STATE = {"RUNNING":"运行中", "ALARM":"告警", "IDLE":"空闲", "OFFLINE":"离线"}
MODE = {"AUTO":"自动", "MANUAL":"手动", "UNKNOWN":"未知"}
ALARMS = {"E201":"定位异常", "E301":"出口阻塞"}
IDENTIFIER = re.compile(r"(?<![A-Za-z0-9_-])(?:AGV|ST|CV)[0-9]{2}(?![A-Za-z0-9_-])", re.I)
CONTROL = re.compile("重启|复位|启动|停止|停机|开机|关闭|控制|切换|搬到|移动|下发|写入|重置|解除|清除|调度|急停|派发|放行|(?:请|帮我|立即|让|命令).*(?:搬运|执行)")


def device_question(text):
    # Identifiers such as ST01 can also be material codes.
    if re.search("库存|库位|预占|料箱分格|冻结申请记录", text) and not re.search("设备|堆垛机|输送线|演练", text):
        return False
    return bool(IDENTIFIER.search(text) or re.search(
        r"堆垛机|输送线|传送带|AGV|PLC|VCS|活动告警|设备(?:列表|有哪些|都正常|运行|状态|概览|故障|报警|告警|离线|异常|在线|情况|任务)|"
        r"(?:哪些|所有|异常|离线|在线|告警|故障|演练)设备|设备.*(?:告警|报警|故障|离线|异常)", text, re.I))


MAX_SAMPLE_AGE_SECONDS = 60


def current_sample(row, now):
    """过期、未来或离线采样均不能作为当前告警与任务的证据。"""
    age = (now - datetime.fromisoformat(row["collectedAt"])).total_seconds()
    return row["state"] != "OFFLINE" and 0 <= age <= MAX_SAMPLE_AGE_SECONDS


def describe(row, now):
    name = TYPE[row["type"]] + " " + row["id"]
    sampled = datetime.fromisoformat(row["collectedAt"])
    stamp = sampled.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    if not current_sample(row, now):
        reason = "离线" if row["state"] == "OFFLINE" else "采集时间无效或已过期"
        return f"{name} · {reason}，不能确认当前位置和任务。上次采集 {stamp}"
    fields = [name, STATE[row["state"]], MODE[row["mode"]] + "模式"]
    if row["position"]:
        fields.append("位置 " + row["position"])
    fields.append("任务 " + row["task"] if row["task"] else "无活动任务")
    if row["alarm"]:
        fields.append(row["alarm"] + " " + ALARMS.get(row["alarm"], "未识别告警"))
    return " · ".join([*fields, "采集 " + stamp])


async def answer_devices(text, read, *, observations=None):
    def result(message, status="CLARIFICATION_REQUIRED"):
        return dict(intent="VCS_DEMO", status=status, answer=LABEL + "\n" + message)

    if CONTROL.search(text):
        return result("这里只提供只读问答，不能发送设备指令。")
    if re.search("实际|真实|现场|昨天|历史|上周|过去|跨仓|订单|库存|效率|出库延迟|生产仓|WH[0-9]", text, re.I):
        return result("仅支持演练仓当前状态，不可用来判断真实业务、历史趋势或延误原因。")
    if not read:
        return result("未启用设备演练。可用本地演练脚本查询设备概览、单机状态和活动告警。")
    ids = set(IDENTIFIER.findall(text.upper()))
    if len(ids) > 1 or re.search(r"(?:ST|CV|AGV)[-_]?[0-9]", IDENTIFIER.sub("",text), re.I):
        return result("请指定一台设备，例如 ST01、CV01 或 AGV02。")
    device = next(iter(ids), None)
    alarms = bool(re.search("告警|报警|故障", text)) and not device
    tool = "vcs_device_status" if device else "vcs_active_alarms" if alarms else "vcs_device_overview"
    try:
        reply = await read(tool, {"device_id":device} if device else {})
        if device and reply.get("status") == 404:
            return result(f"演练仓没有设备 {device}。请查询设备概览核对编号。")
        data = reply["data"]
        if reply["success"] is not True or data["simulation"] is not True or data["warehouse"] != "VCS-DEMO":
            raise ValueError
        rows = data["devices"]
        if not isinstance(rows, list) or (device and [r["id"] for r in rows] != [device]):
            raise ValueError
        if not rows and not alarms:
            raise ValueError
        if not device:
            kinds = [k for k, label in TYPE.items() if label in text.upper().replace("传送带","输送线")]
            if kinds:
                rows = [r for r in rows if r["type"] in kinds]
            if "离线" in text and not re.search("在线.*离线|离线.*在线", text):
                rows = [r for r in rows if r["state"] == "OFFLINE"]
            elif "在线" in text and "离线" not in text:
                rows = [r for r in rows if r["state"] != "OFFLINE"]
            elif "异常" in text:
                rows = [r for r in rows if r["state"] in {"OFFLINE","ALARM"}]
        now = datetime.now(timezone.utc)
        lines = [describe(row, now) for row in rows]
        if observations is not None:
            for row in rows:
                if not current_sample(row, now):
                    observations.append("unavailable")
                elif row["state"] == "ALARM" or row.get("alarm"):
                    observations.append({"E301":"blocked","E201":"position"}.get(row.get("alarm"), "alarm"))
                    if row.get("task"):
                        observations.append("task_alarm")
        title = "活动告警" if alarms else "设备状态"
        return result(f"{title} · {len(lines)} 台（北京时间）\n" + "\n".join(lines), "SUCCESS")
    except (KeyError, ValueError, TypeError, AttributeError, TimeoutError):
        return result("未取得有效的演练数据，无法确认设备状态。", "FAILED")
