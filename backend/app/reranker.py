import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from . import config

_WORD_RE = re.compile(r"[a-z0-9]+")


def _terms(text):
    return set(_WORD_RE.findall(text.lower()))


def score(query, chunks):
    if not chunks:
        return []

    query_terms = _terms(query)
    texts = [c["text"] for c in chunks]

    # fresh TF-IDF fit on just this candidate set + the query - a small,
    # query-scoped model gives sharper separation than the global index
    vectorizer = TfidfVectorizer(stop_words="english")
    try:
        matrix = vectorizer.fit_transform(texts + [query])
        sims = cosine_similarity(matrix[-1], matrix[:-1])[0]
    except ValueError:
        sims = [0.0] * len(chunks)

    scored = []
    for chunk, tfidf_sim in zip(chunks, sims):
        chunk_terms = _terms(chunk["text"])
        overlap = len(query_terms & chunk_terms)
        coverage = overlap / max(1, len(query_terms))
        exact_phrase_bonus = 0.15 if query.lower().strip() and query.lower().strip() in chunk["text"].lower() else 0.0
        fusion_prior = chunk.get("fusion_score", 0.0) * 2.0  # carry forward retrieval signal, don't discard it

        final = (0.55 * tfidf_sim) + (0.30 * coverage) + exact_phrase_bonus + (0.05 * fusion_prior)
        scored.append({**chunk, "rerank_score": round(float(final), 4)})

    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    return scored


def rerank(query, chunks, keep_k=config.RERANK_KEEP_K):
    return score(query, chunks)[:keep_k]
