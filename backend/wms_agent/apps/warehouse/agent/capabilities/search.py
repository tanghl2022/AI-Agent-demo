"""从已授权的请求级候选中检索。索引只保存本地定义，不缓存用户或结果。"""
from .catalog import describe


def terms(text):
    """中文相邻双字与英文片段可在无向量服务时运行。"""
    import re
    return frozenset(term for word in re.findall(r"[一-鿿]+|[a-z0-9_]+",text.lower())
                     for term in ([word] if word.isascii() else
                                  [word[i:i+2] for i in range(len(word)-1)]))


def search(text, labels, required=()):
    """只返回输入目录的子集。明确目标优先，同分保留注册顺序。"""
    descriptions = describe(labels)
    query = terms(text)
    scores = {key: len(query & terms(label+" "+descriptions[key])) for key,label in labels.items()}
    ordered = sorted(labels,key=lambda key:(key not in required,-scores[key]))
    return {key:labels[key] for key in ordered}
