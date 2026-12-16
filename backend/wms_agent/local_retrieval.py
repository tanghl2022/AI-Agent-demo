"""Local-only inference. The cache holds vectors, never authorization decisions."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from collections import OrderedDict
import os


class LocalVectors:
    def __init__(self, encoder, reranker=None):
        self.encoder = encoder
        self.reranker = reranker
        self.cache = OrderedDict()
        self.lock = Lock()

    def search(self, documents, query, sparse):
        # Only score the exact content Java authorized for this request.
        texts = [d.text for d in documents]
        keys = [sha256(t.encode()).digest() for t in texts]
        with self.lock:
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
        scores = [float(v @ vector) for v in matrix]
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


@lru_cache(maxsize=1)
def local_vectors():
    encoder = os.getenv("WMS_LOCAL_EMBEDDING")
    if not encoder:
        return None
    reranker = os.getenv("WMS_LOCAL_RERANKER")
    from sentence_transformers import SentenceTransformer, CrossEncoder
    options = dict(local_files_only=True, trust_remote_code=False, device="cpu")
    return LocalVectors(SentenceTransformer(str(Path(encoder).resolve(strict=True)), **options),
                        CrossEncoder(str(Path(reranker).resolve(strict=True)), **options) if reranker else None)
