"""从已授权的请求级候选中检索。索引只保存本地定义，不缓存用户或结果。"""
from wms_agent.config import PLANNING
from .descriptor import DIRECTORY


def terms(text):
    """中文相邻双字与英文片段可在无向量服务时运行。"""
    import re
    return frozenset(term for word in re.findall(r"[一-鿿]+|[a-z0-9_]+",text.lower())
                     for term in ([word] if word.isascii() else
                                  [word[i:i+2] for i in range(len(word)-1)]))


INDEX = {key:terms(spec.label+" "+spec.description) for key,spec in DIRECTORY.items()}


def search(text, labels, required=(), *, record=True):
    """只返回输入目录的子集。明确目标优先，同分保留注册顺序。"""
    query = terms(text)
    scores = {key: len(query & (INDEX[key] if key in INDEX else terms(label)))
              for key,label in labels.items()}
    # 完整口语短语优先于零散双字，重复说法不叠加权重。
    matched = {key for key in labels if key in DIRECTORY
               and any(phrase in text for phrase in DIRECTORY[key].search_phrases)}
    ordered = sorted(labels, key=lambda key: (key not in required, key not in matched, -scores[key]))
    limit = max(PLANNING.search_limit, len(set(required).intersection(labels)))
    selected = {key:labels[key] for key in ordered[:limit]}
    from wms_agent.observability.context import current
    meter = current.get()
    if record and meter is not None:
        meter["_selection"] = dict(eligible=len(labels), candidates=list(selected.values()))
    return selected
