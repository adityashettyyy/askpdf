import re
from collections import defaultdict
from rank_bm25 import BM25Okapi
import numpy as np
from . import config, db
from .embeddings import LSAEmbedder

_state = {"bm25": None, "embedder": None, "chunk_ids": [], "doc_ids": [], "vectors": None, "tokenized": []}


_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")


def _tokenize(text):
    # Regex tokens rather than str.split(): "uptime." / "(12)" / "99.9%" would
    # otherwise never match the bare query terms "uptime" / "12" / "99.9".
    return _TOKEN_RE.findall(text.lower())


def build_index():
    """Rebuild the in-memory index from everything currently in the DB.
    Called after every ingest. Fine at this scale (thousands of chunks);
    the natural next step at real scale is an incremental ANN index
    (e.g. pgvector/HNSW) instead of a full rebuild."""
    chunks = db.all_chunks()
    if not chunks:
        _state.update(bm25=None, embedder=None, chunk_ids=[], doc_ids=[], vectors=None, tokenized=[])
        return

    texts = [c["text"] for c in chunks]
    chunk_ids = [c["id"] for c in chunks]
    doc_ids = [c["doc_id"] for c in chunks]
    tokenized = [_tokenize(t) for t in texts]

    bm25 = BM25Okapi(tokenized)

    embedder = LSAEmbedder()
    embedder.fit(texts)
    vectors = embedder.encode(texts)

    # Single atomic swap so a concurrent query never sees a half-built index.
    _state.update(bm25=bm25, embedder=embedder, chunk_ids=chunk_ids, doc_ids=doc_ids, vectors=vectors, tokenized=tokenized)


def _allowed_mask(doc_filter):
    """Boolean mask over the index restricted to doc_filter (None = all)."""
    if doc_filter is None:  # None = unrestricted; an EMPTY filter matches nothing
        return np.ones(len(_state["chunk_ids"]), dtype=bool)
    allowed = set(doc_filter)
    return np.array([d in allowed for d in _state["doc_ids"]], dtype=bool)


def _bm25_ranked(query, top_k, mask):
    if _state["bm25"] is None:
        return []
    scores = np.array(_state["bm25"].get_scores(_tokenize(query)), dtype=float)
    scores[~mask] = -np.inf
    order = np.argsort(scores)[::-1][:top_k]
    return [_state["chunk_ids"][i] for i in order if scores[i] > 0]


def _vector_ranked(query, top_k, mask):
    if _state["embedder"] is None:
        return []
    qvec = _state["embedder"].encode_one(query)
    sims = _state["vectors"] @ qvec
    sims[~mask] = -np.inf
    order = np.argsort(sims)[::-1][:top_k]
    return [_state["chunk_ids"][i] for i in order if np.isfinite(sims[i])]


def reciprocal_rank_fusion(ranked_lists, k=config.RRF_K):
    scores = defaultdict(float)
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked):
            scores[doc_id] += 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def hybrid_search(query, top_k=config.HYBRID_TOP_K, doc_filter=None, mode="hybrid"):
    """Returns list of chunk dicts, fused-ranked, optionally restricted to
    a subset of document ids (used by the multi-hop planner to pin a
    sub-query to one document).

    `mode` selects the retrievers: "hybrid" (BM25 + LSA fused with RRF, the
    default), "bm25" or "vector". The single-retriever modes exist so the
    ablation study can measure what fusion actually adds."""
    if mode not in ("hybrid", "bm25", "vector"):
        raise ValueError(f"unknown retrieval mode: {mode}")
    if _state["bm25"] is None:
        return []

    # The document filter is applied *before* ranking. Filtering the fused
    # list afterwards (the original behaviour) starves per-document
    # sub-queries: if another document dominates the global top-N, the pinned
    # document contributes few or zero candidates.
    mask = _allowed_mask(doc_filter)
    ranked_lists = []
    if mode in ("hybrid", "bm25"):
        ranked_lists.append(_bm25_ranked(query, top_k * 2, mask))
    if mode in ("hybrid", "vector"):
        ranked_lists.append(_vector_ranked(query, top_k * 2, mask))
    fused = reciprocal_rank_fusion(ranked_lists)

    candidate_ids = [cid for cid, _ in fused]
    chunks = db.chunks_by_ids(candidate_ids)

    fused_score = dict(fused)
    for c in chunks:
        c["fusion_score"] = round(fused_score.get(c["id"], 0.0), 5)
    return chunks[:top_k]


def is_ready():
    return _state["bm25"] is not None