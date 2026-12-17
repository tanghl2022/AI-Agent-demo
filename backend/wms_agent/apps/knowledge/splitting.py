"""Versioned, page-local splitting. Never generate source from overlapping chunks."""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from wms_agent.apps.knowledge.index import cosine, terms
from wms_agent.apps.knowledge.local_retrieval import local_vectors, FeatureEncoder


class Strategy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["auto","fixed","heading","paragraph","semantic","qa"] = "auto"
    size: int = Field(default=800, ge=80, le=1000)
    minimum: int = Field(default=100, ge=0, le=1000)
    overlap: int = Field(default=80, ge=0, le=400)
    parent: int = Field(default=2000, ge=0, le=6000)
    threshold: float = Field(default=.45, ge=0, le=1)
    tables: bool = True
    qa: bool = True
    semantic: bool = False
    paragraphs: bool = True


def config(raw):
    try:
        s = Strategy.model_validate(raw)
        if s.minimum > s.size or s.overlap > s.size // 2 or 0 < s.parent < s.size:
            raise ValueError
        return s.model_dump()
    except ValueError:
        raise ValueError("请检查策略参数，最小长度不能超过上限，重叠不能超过一半，父段不能短于子片") from None


HEADING = re.compile(r"^(#{1,6}\s+|第[一二三四五六七八九十百零〇\d]+[章节篇条]|[一二三四五六七八九十]+、|\d+(?:\.\d+)*[.、\s])")
QUESTION = re.compile(r"^(?:问(?:题)?|Q(?:uestion)?)\s*\d*\s*[:：]", re.I)
TABLE = re.compile(r"^\|.*\|$")


def sections(text, s):
    path = []
    block = []
    kind = "正文"
    for line in text.splitlines(keepends=True):
        clean = line.strip()
        table = s.tables and bool(TABLE.match(clean))
        heading = s.mode in ("auto","heading") and HEADING.match(clean)
        question = (s.qa or s.mode == "qa") and QUESTION.match(clean)
        if heading or question or table != (kind == "表格"):
            if block:
                yield " / ".join(path),kind,"".join(block)
            block = []
            kind = "表格" if table else "问答" if question else "正文"
            if heading:
                prefix = heading[1]
                level = (prefix.count("#") if prefix.startswith("#") else
                         2 if "节" in prefix or "条" in prefix else 1+prefix.rstrip(". ").count("."))
                path = path[:level-1] + [clean[:100]]
        block.append(line)
    if block:
        yield " / ".join(path),kind,"".join(block)


def semantic_edges(text, engine, threshold):
    units = [m for m in re.finditer(r"[^。！？!?\n]+[。！？!?\n]*",text) if m[0].strip()]
    if len(units)<2:
        return set()
    if len(units)>5000:
        raise ValueError("语义单元过多，请按章节拆分文档")
    if engine:
        with engine.lock:
            vectors=engine.encoder.encode([m[0] for m in units], normalize_embeddings=True)
        scores=(float(a @ b) for a,b in zip(vectors,vectors[1:]))
    else:
        vectors=[terms(m[0],True) for m in units]
        scores=(cosine(a,b) for a,b in zip(vectors,vectors[1:]))
    return {m.end() for m,score in zip(units,scores) if score<threshold}


def split(pages, raw):
    s=Strategy(**config(raw))
    semantic=s.semantic or s.mode=="semantic"
    engine=local_vectors() if semantic else None
    if engine and isinstance(engine.encoder,FeatureEncoder):
        engine=None
    if len(pages)>5000 or sum(map(len,pages))>1000000:
        raise ValueError("解析文本过大，请拆分文档")
    chunks=[]
    group=0
    for page,text in enumerate(pages,1):
        for section,kind,body in sections(text,s):
            if not body.strip():
                continue
            group+=1
            length=start=0
            edges=semantic_edges(body,engine,s.threshold) if semantic and kind=="正文" and len(body)>s.minimum else set()
            while start<len(body):
                end=min(len(body),start+s.size)
                floor=start+max(1,s.minimum,s.overlap+1)
                boundary=next((i for i in range(floor,end+1) if i in edges),None) if edges else None
                if boundary:
                    end=boundary
                elif end<len(body) and (s.paragraphs or s.mode=="paragraph" or kind=="表格"):
                    newline=body.rfind("\n",floor-1,end)
                    if newline>=0:
                        end=newline+1
                part=body[start:end].strip()
                if part:
                    if length+len(part)+1>s.parent:
                        group+=1
                        length=0
                    chunks.append(dict(page=page,text=part,enabled=True,section=section,kind=kind,
                                       parent=group if s.parent else 0))
                    length+=len(part)+1
                    if len(chunks)>500:
                        raise ValueError("超过 500 片，请调大切片长度或拆分文档")
                if end==len(body):
                    break
                aligned=boundary or body[end-1]=="\n" and (s.paragraphs or kind=="表格" or s.mode=="paragraph")
                start=end if aligned else end-s.overlap
    if not chunks:
        raise ValueError("没有可提取的文本")
    return chunks,dict(s.model_dump(),engine=("本地语义模型" if engine else "词项近似") if semantic else "未启用")
