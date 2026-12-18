"""使用服务端版本标识归并引用，禁止从展示字符串反推文件路径。"""
from wms_agent.security.publication import public


def location(doc, chunk):
    return dict(base=doc["base"], title=doc["title"], rev=doc["rev"],
                filename=doc.get("filename") or "", page=chunk["page"], seq=chunk["seq"],
                section=chunk.get("section") or "", chunkId=str(chunk.get("chunkId") or ""))


def documents(hits, refs):
    """只聚合已核验引用。缺少版本定位信息时整体回退到原有文本引用。"""
    grouped = {}
    for number in sorted(refs):
        hit = hits[number-1]
        where = hit.get("location")
        if not where:
            return []
        key = (where["base"],where["title"],where["rev"])
        doc = grouped.setdefault(key, dict(base=key[0],title=key[1],rev=key[2],
                                           filename=where["filename"],citations=[]))
        doc["citations"].append(dict(index=number,page=where["page"],seq=where["seq"],
                                     section=where["section"],chunkId=where["chunkId"],
                                     text=hit["text"],context=hit.get("context") or hit["text"]))
    return public(list(grouped.values()))
