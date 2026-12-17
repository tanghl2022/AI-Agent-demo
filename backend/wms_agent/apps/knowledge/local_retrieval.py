"""Local-only inference. The cache holds vectors, never authorization decisions."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from collections import OrderedDict
import os
import base64
import struct
import math


class LocalVectors:
    def __init__(self, encoder, reranker=None):
        self.encoder = encoder
        self.reranker = reranker
        self.cache = OrderedDict()
        self.lock = Lock()

    def encode_document(self, chunks):
        with self.lock:
            matrix = self.encoder.encode([c["text"] for c in chunks], normalize_embeddings=True)
        return [base64.b64encode(struct.pack(f"<{len(v)}f", *v)).decode("ascii") for v in matrix]

    def search(self, documents, query, sparse, saved=None):
        # Only score the exact content Java authorized for this request.
        texts = [d.text for d in documents]
        keys = [sha256(t.encode()).digest() for t in texts]
        with self.lock:
            if saved:
                for key, blob in zip(keys, saved):
                    if blob and key not in self.cache:
                        size = self.encoder.get_sentence_embedding_dimension()
                        data = base64.b64decode(blob, validate=True)
                        if not size or len(data) != size * 4:
                            raise ValueError("向量维度不匹配，需要重建索引")
                        value = struct.unpack(f"<{size}f", data)
                        if not all(math.isfinite(x) for x in value):
                            raise ValueError("本地索引需要重建")
                        self.cache[key] = value
            missing = {k: t for k, t in zip(keys, texts) if k not in self.cache}
            if missing:
                vectors = self.encoder.encode(list(missing.values()), normalize_embeddings=True)
                self.cache.update(zip(missing, vectors))
            matrix = [self.cache[k] for k in keys]
            for key in keys:
                self.cache.move_to_end(key)
            while len(self.cache) > 4096:
                self.cache.popitem(last=False)
            vector = self.encoder.encode([query], normalize_embeddings=True)[0]
        scores = [float(sum(x*y for x,y in zip(v,vector,strict=True))) if isinstance(v,tuple)
                  else float(v @ vector) for v in matrix]
        order = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
        dense = [documents[i] for i in order[:20] if scores[i] >= .55]
        weights = {}
        for ranking in (sparse, dense):
            for i, doc in enumerate(ranking):
                weights[id(doc)] = weights.get(id(doc), 0) + 1 / (60+i)
        candidates = sorted((d for d in documents if id(d) in weights),
                            key=lambda d: -weights[id(d)])[:12]
        if candidates and self.reranker:
            with self.lock:
                values = self.reranker.predict([(query, d.text) for d in candidates])
            candidates = [d for _, d in sorted(zip(values, candidates), key=lambda pair: -float(pair[0]))]
        return candidates[:3]


class FeatureEncoder:
    """Offline signed feature hashing; does not require a remote embedding provider."""
    def get_sentence_embedding_dimension(self):
        return 1024

    def encode(self, texts, normalize_embeddings=True):
        from wms_agent.apps.knowledge.index import terms
        result = []
        for text in texts:
            vector = [0.0] * self.get_sentence_embedding_dimension()
            for term, count in terms(text, True).items():
                digest = sha256(term.encode()).digest()
                index = int.from_bytes(digest[:2], "big") % len(vector)
                vector[index] += (1 if digest[2] & 1 else -1) * (1 + math.log(count))
            norm = math.sqrt(sum(v*v for v in vector)) or 1
            result.append(tuple(v / norm for v in vector))
        return result


def encoder_id():
    path = os.getenv("WMS_LOCAL_EMBEDDING")
    if not path and os.getenv("WMS_FEATURE_INDEX") == "true":
        return sha256(b"wms-feature-1024-v1").hexdigest()
    if not path:
        return ""
    # Use immutable model directories or bump the revision when replacing weights.
    identity = str(Path(path).resolve()) + "|" + os.getenv("WMS_EMBEDDING_REVISION", "1")
    return sha256(identity.encode()).hexdigest()


@lru_cache(maxsize=1)
def local_vectors():
    encoder = os.getenv("WMS_LOCAL_EMBEDDING")
    if not encoder and os.getenv("WMS_FEATURE_INDEX") == "true":
        return LocalVectors(FeatureEncoder())
    if not encoder:
        return None
    reranker = os.getenv("WMS_LOCAL_RERANKER")
    from sentence_transformers import SentenceTransformer, CrossEncoder
    options = dict(local_files_only=True, trust_remote_code=False, device="cpu")
    return LocalVectors(SentenceTransformer(str(Path(encoder).resolve(strict=True)), **options),
                        CrossEncoder(str(Path(reranker).resolve(strict=True)), **options) if reranker else None)
