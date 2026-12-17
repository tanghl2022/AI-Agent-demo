"""Trusted local corpus only. Build once at startup, rank within ACL partitions."""
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from pydantic import BaseModel, Field, ConfigDict

ALIASES = {"锁定":"冻结", "锁库":"冻结", "占用":"预占", "补仓":"补货", "采购建议":"补货",
           "货位":"库位","移仓":"移库","解锁":"解冻","盘库":"盘点"}


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    topic: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    revision: int = Field(gt=0)
    tenant: str = Field(min_length=1)
    warehouse: str = Field(min_length=1)
    roles: list[str] = Field(min_length=1)
    file: str
    published: bool


def pages(path):
    if path.stat().st_size > 10_000_000:
        raise ValueError("文档过大")
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        for page in PdfReader(path).pages:
            yield page.extract_text() or ""
    elif path.suffix.lower() == ".docx":
        from docx import Document as Word
        doc = Word(path)
        from docx.table import Table
        lines = []
        for block in doc.iter_inner_content():
            if isinstance(block, Table):
                for row in block.rows:
                    lines.append("| "+" | ".join(c.text.replace("\n"," ") for c in row.cells)+" |")
            else:
                heading = re.match(r"Heading ([1-6])", block.style.name if block.style else "")
                lines.append(("#"*int(heading[1])+" " if heading else "")+block.text)
        yield "\n".join(lines)
    elif path.suffix.lower() in {".md",".txt"}:
        yield path.read_text(encoding="utf-8-sig")
    else:
        raise ValueError("不支持的知识文件")


def terms(text, concepts=False):
    text = text.lower()
    if concepts:
        for key, value in ALIASES.items():
            text = text.replace(key,value)
    tokens = Counter()
    for word in re.findall(r"[a-z0-9_-]+|[\u3400-\u9fff]+", text):
        if word.isascii():
            tokens[word] += 1
        else:
            tokens.update(word[i:i+2] for i in range(len(word)-1))
    return tokens


def cosine(x,y):
    return sum(x[k]*y[k] for k in x)/math.sqrt(max(1,sum(n*n for n in x.values())*sum(n*n for n in y.values())))


@dataclass
class Chunk:
    citation: str
    text: str
    lexical: Counter
    vector: Counter


class Index:
    def __init__(self, manifest=None):
        self.partitions = {}
        if not manifest:
            return
        path = Path(manifest).resolve()
        latest = {}
        for record in json.loads(path.read_text(encoding="utf-8-sig")):
            doc = Document.model_validate(record)
            key = doc.tenant, doc.warehouse, doc.topic
            if doc.published:
                if key in latest and latest[key].revision == doc.revision:
                    raise ValueError("制度版本重复")
                if key not in latest or latest[key].revision < doc.revision:
                    latest[key] = doc
        for doc in latest.values():
            source = (path.parent/doc.file).resolve()
            source.relative_to(path.parent)
            count = 0
            for page, text in enumerate(pages(source),1):
                for offset in range(0,len(text),420):
                    part = text[offset:offset+480].strip()
                    if not part:
                        continue
                    count += 1
                    label = f"[{doc.topic} v{doc.revision} p{page} §{count}]"
                    value = doc.topic+" "+part
                    chunk = Chunk(label,part,terms(value),terms(value,True))
                    for role in set(doc.roles):
                        self.partitions.setdefault((doc.tenant,doc.warehouse,role),[]).append(chunk)
                    if offset+480>=len(text):
                        break
            if not count:
                raise ValueError("文档无可提取文本")

    def search(self, scope, query, limit=3, *, strategy="rerank"):
        docs = self.partitions.get(scope,[])
        q, vector = terms(query), terms(query,True)
        if not docs or not vector:
            return []
        n = len(docs)
        avg = max(1,sum(d.lexical.total() for d in docs)/n)
        idf = {k:math.log((n+1)/(.5+sum(k in d.lexical for d in docs))) for k in q}
        def bm25(d):
            norm = 1.2*(.25+.75*d.lexical.total()/avg)
            return sum(idf[k]*2.2*d.lexical[k]/(d.lexical[k]+norm) for k in q)
        scores = Counter()
        # 评测共享生产打分逻辑，可分别禁用召回分支或本地重排。
        branches = {"bm25": lambda d: bm25(d), "vector": lambda d: cosine(vector,d.vector)}
        for branch in ([strategy] if strategy in branches else branches):
            values = [branches[branch](d) for d in docs]
            for rank,i in enumerate(sorted(range(n),key=values.__getitem__,reverse=True)[:30]):
                if values[i]>0:
                    scores[i] += 1/(60+rank)
        def rerank(i):
            d = docs[i]
            coverage = len(vector.keys() & d.vector.keys())/len(vector)
            return scores[i]+.08*coverage+.12*(query.lower() in d.text.lower())
        return [docs[i] for i in sorted(scores,key=rerank if strategy=="rerank" else scores.get,reverse=True)[:limit]]
