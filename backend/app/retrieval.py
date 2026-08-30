from collections import defaultdict
from rank_bm25 import BM25Okapi
import numpy as np
from . import config, db
from .embeddings import LSAEmbedder

_state = {"bm25": None, "embedder": None, "chunk_ids": [], "vectors": None, "tokenized": []}


def _tokenize(text):
    return text.lower().split()


def build_index():
    """Rebuild the in-memory index from everything currently in the DB.
    Called after every ingest. Fine at this scale (thousands of chunks);
    the natural next step at real scale is an incremental ANN index
    (e.g. pgvector/HNSW) instead of a full rebuild."""
    chunks = db.all_chunks()
    if not chunks:
        _state.update(bm25=None, embedder=None, chunk_ids=[], vectors=None, tokenized=[])
        return

    texts = [c["text"] for c in chunks]
    chunk_ids = [c["id"] for c in chunks]
    tokenized = [_tokenize(t) for t in texts]

    bm25 = BM25Okapi(tokenized)

    embedder = LSAEmbedder()
    embedder.fit(texts)
    vectors = embedder.encode(texts)

    _state.update(bm25=bm25, embedder=embedder, chunk_ids=chunk_ids, vectors=vectors, tokenized=tokenized)


def _bm25_ranked(query, top_k):
    if _state["bm25"] is None:
        return []
    scores = _state["bm25"].get_scores(_tokenize(query))
    order = np.argsort(scores)[::-1][:top_k]
    return [_state["chunk_ids"][i] for i in order if scores[i] > 0]


def _vector_ranked(query, top_k):
    if _state["embedder"] is None:
        return []
    qvec = _state["embedder"].encode_one(query)
    sims = _state["vectors"] @ qvec
    order = np.argsort(sims)[::-1][:top_k]
    return [_state["chunk_ids"][i] for i in order]


def reciprocal_rank_fusion(ranked_lists, k=config.RRF_K):
    scores = defaultdict(float)
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked):
            scores[doc_id] += 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def hybrid_search(query, top_k=config.HYBRID_TOP_K, doc_filter=None):
    """Returns list of chunk dicts, fused-ranked, optionally restricted to
    a subset of document ids (used by the multi-hop planner to pin a
    sub-query to one document)."""
    if _state["bm25"] is None:
        return []

    bm25_ids = _bm25_ranked(query, top_k * 2)
    vec_ids = _vector_ranked(query, top_k * 2)
    fused = reciprocal_rank_fusion([bm25_ids, vec_ids])

    candidate_ids = [cid for cid, _ in fused]
    chunks = db.chunks_by_ids(candidate_ids)
    if doc_filter:
        chunks = [c for c in chunks if c["doc_id"] in doc_filter]

    fused_score = dict(fused)
    for c in chunks:
        c["fusion_score"] = round(fused_score.get(c["id"], 0.0), 5)
    return chunks[:top_k]


def is_ready():
    return _state["bm25"] is not None
