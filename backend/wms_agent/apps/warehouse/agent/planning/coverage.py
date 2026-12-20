"""只按本轮实际成功的观察计算完成度，保留原任务与目标之间的映射。"""
from ..capabilities.descriptor import required
from ..state.observation import observations
from .contracts import LABELS


def progress(item):
    """读取成功与证据完整分开记录，避免空结果、截断和服务故障混淆。"""
    if item is None:
        return "待查询"
    if item.status != "SUCCESS":
        return "未核实"
    if item.truncated:
        return "明细未完整展示"
    return "无匹配记录" if item.matched is False else "已核实"


def coverage(state):
    labels = state.get("labels", LABELS)
    observed = observations(state["results"])
    rows = []
    for key in state.get("expected", state["tasks"]):
        item = observed.get(key)
        rows.append(dict(label=labels[key], capability=key, progress=progress(item),
                         covered=bool(item and required(key) in item.evidence),
                         supplemental=key in state.get("supplemental", [])))
    return rows
