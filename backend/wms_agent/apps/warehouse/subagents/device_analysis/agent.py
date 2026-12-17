"""演练设备分析。只允许设备适配器确认过的当前观测进入研判。"""
from dataclasses import dataclass
import re
from typing import Callable

from ...agent.devices import IDENTIFIER, answer_devices
from ...models.diagnosis import DeviceGoal


@dataclass(frozen=True)
class DeviceAnalysisSubAgent:
    read: Callable

    async def analyze(self, text, goal=None):
        # 明确编号优先。告警列表无法覆盖离线设备，涉及可用性时改查概览。
        if goal == DeviceGoal.SINGLE:
            query = IDENTIFIER.search(text.upper())[0]
        elif goal in {DeviceGoal.ALARMS, DeviceGoal.OVERVIEW}:
            overview = goal == DeviceGoal.OVERVIEW or re.search("离线|在线|概览|可用性", text)
            query = "设备概览" if overview else "活动告警"
            for kind in ("堆垛机", "输送线", "AGV"):
                if kind in text.upper().replace("传送带", "输送线"):
                    query += kind
        else:
            query = text
        observations = []
        result = await answer_devices(query, self.read, observations=observations)
        if result["status"] != "SUCCESS":
            return result

        flags = list(dict.fromkeys(observations))
        checks = []
        if "blocked" in flags:
            checks.append("出口阻塞可能限制输送能力，先核对出口积放与放行记录")
        if "position" in flags:
            checks.append("定位异常需核对堆垛机任务切换与位置反馈")
        if "task_alarm" in flags:
            checks.append("告警设备有活动任务，需核对任务是否等待或重试")
        if "alarm" in flags:
            checks.append("核对告警码与设备任务时间线")
        if "unavailable" in flags:
            checks.append("离线或过期采样只能说明观测不完整，需核对采集链路")
        if checks:
            result["answer"] += "\n**演练风险**　" + "。".join(checks) + "。"
        result["evidence"] = {"source": "VCS-DEMO", "flags": flags}
        return result
