"""只按本轮实际成功的观察计算完成度，保留原任务与目标之间的映射。"""
from ..capabilities.descriptor import required
from ..state.observation import Observation
from .contracts import LABELS


def coverage(state):
    labels = state.get("labels", LABELS)
    observed = {key: Observation.from_result(key, value) for key, value in state["results"].items()}
    rows = []
    for key in state.get("expected", state["tasks"]):
        item = observed.get(key)
        rows.append(dict(label=labels[key], capability=key,
                         covered=bool(item and required(key) in item.evidence),
                         supplemental=key in state.get("supplemental", [])))
    return rows
