"""从已授权的请求级候选中检索。索引只保存本地定义，不缓存用户或结果。"""
from wms_agent.config import PLANNING
from wms_agent.apps.knowledge.index import cosine, terms as concepts
from .descriptor import DIRECTORY


def terms(text):
    """中文相邻双字与英文片段可在无向量服务时运行。"""
    import re
    return frozenset(term for word in re.findall(r"[一-鿿]+|[a-z0-9_]+",text.lower())
                     for term in ([word] if word.isascii() else
                                  [word[i:i+2] for i in range(len(word)-1)]))


INDEX = {key:terms(spec.label+" "+spec.description) for key,spec in DIRECTORY.items()}
VECTORS = {key: concepts(f"{spec.label} {spec.description}", True)
           for key, spec in DIRECTORY.items()}

# 目录名仅用于发现，不是可执行键或外部服务地址。
DOMAINS = {"documents": "仓库单据", "investigation": "库存库位",
           "devices": "设备演练", "rag": "制度知识"}


def domain(key):
    spec = DIRECTORY.get(key)
    return DOMAINS.get(spec.provider, "扩展记录") if spec else "扩展记录"


def preview(text, labels):
    """优先展示命中项的用途，剩余候选用短标签，域名只从本次可用能力生成。"""
    import json
    from .catalog import describe
    candidates = search(text, labels)
    details = describe(dict(list(candidates.items())[:PLANNING.preview_limit]))
    domains = list(dict.fromkeys(domain(key) for key in labels))
    return json.dumps({"业务域": domains, "候选": {**candidates, **details}},
                      ensure_ascii=False, separators=(",", ":"))


def discover(queries, labels):
    """按业务词、英文能力名或域名检索，保留每个搜索词的首选，不以零分项填充。"""
    rankings = []
    for query in dict.fromkeys(q.strip().lower() for q in queries if q.strip()):
        ordered, hits = _rank(query, labels)
        direct = [key for key in labels if query in (domain(key), key.lower())]
        rankings.append(direct or [key for key in ordered if key in hits])
    unique = dict.fromkeys(keys[i] for i in range(PLANNING.search_limit)
                           for keys in rankings if i < len(keys))
    return list(unique)[:PLANNING.search_limit]


def _rank(text, labels, required=(), hints=None):
    """返回本次候选排序及实际命中集合。"""
    query = terms(text)
    vector = concepts(text, True)
    # 双字命中计数保留精确匹配优势，同义词稀疏向量补足字面不相交的候选。
    scores = {}
    for key, label in labels.items():
        lexical = INDEX[key] if key in INDEX else terms(label)
        semantic = VECTORS[key] if key in VECTORS else concepts(label, True)
        scores[key] = len(query & lexical) + cosine(vector, semantic)
        # 只使用授权动作关联的方法元数据，不用正文或外部工具说明扩充权限。
        if hints and key in hints:
            scores[key] += max((len(query & terms(h)) + cosine(vector, concepts(h, True))
                                for h in hints[key]), default=0)
    # 完整口语短语优先于零散双字，重复说法不叠加权重。
    matched = {key for key in labels if key in DIRECTORY
               and any(phrase in text for phrase in DIRECTORY[key].search_phrases)}
    ordered = sorted(labels, key=lambda key: (key not in required, key not in matched, -scores[key]))
    return ordered, matched | {key for key, score in scores.items() if score}


def search(text, labels, required=(), *, record=True, goals=(), hints=None):
    """只返回输入目录的子集。明确目标优先，同分保留注册顺序。"""
    ordered, _ = _rank(text, labels, required, hints)
    if goals:
        # 为每个原文目标保留一个有匹配依据的候选，零分时不强推目录首项。
        preferred = set()
        for cue in goals:
            ranked, hits = _rank(cue, labels)
            if hits:
                preferred.add(ranked[0])
        ordered.sort(key=lambda key: (key not in required, key not in preferred))
    limit = max(PLANNING.search_limit, len(set(required).intersection(labels)))
    selected = {key:labels[key] for key in ordered[:limit]}
    from wms_agent.observability.context import current
    meter = current.get()
    if record and meter is not None:
        meter["_selection"] = dict(eligible=len(labels), candidates=list(selected.values()))
    return selected
