import re
from . import llm_client, config, retrieval, reranker

ROUTE_MIN_RELATIVE_SCORE = 0.5   # a document is relevant if its best chunk scores >= 50% of the top chunk
ROUTE_MAX_DOCS = 4
ROUTE_POOL = 12                  # chunks examined when deciding which documents a question is about

COMPARISON_WORDS = {"compare", "comparison", "versus", "vs", "vs.", "difference", "differences",
                     "contrast", "across", "both", "each of", "relative to"}


def _norm_title(text):
    return re.sub(r"[\s_\-]+", " ", text.lower()).strip()


def _mentioned_doc_titles(question, titles):
    q_lower = question.lower()
    q_norm = _norm_title(question)
    mentioned = [t for t in titles if t.lower() in q_lower or _norm_title(t) in q_norm]
    for t in titles:
        if t not in mentioned and _fuzzy_contains(q_lower, t.lower(), titles):
            mentioned.append(t)
    return mentioned


def _fuzzy_contains(haystack, needle, titles=()):
    # loose match on the first significant word of a title, so "the SLA doc"
    # matches a title like "SLA_Agreement_2024". A shared prefix such as a
    # company name ("Northwind_...") identifies nothing, so only use first
    # words that are unique among the titles in scope.
    first_word = re.split(r"[\s_\-]+", needle)[0]
    shared = sum(1 for t in titles if re.split(r"[\s_\-]+", t.lower())[0] == first_word)
    return len(first_word) > 3 and first_word in haystack and shared <= 1


def _looks_multi_hop(question, titles):
    q_lower = question.lower()
    has_comparison_word = any(w in q_lower for w in COMPARISON_WORDS)
    doc_mentions = _mentioned_doc_titles(question, titles)
    is_long = len(question.split()) > 22
    return has_comparison_word or len(doc_mentions) >= 2 or is_long, doc_mentions


def _heuristic_plan(question, titles):
    multi_hop, doc_mentions = _looks_multi_hop(question, titles)
    if not multi_hop:
        return {"mode": "single", "sub_queries": [{"question": question, "doc_hint": None}]}

    if len(doc_mentions) >= 2:
        sub_queries = [{"question": question, "doc_hint": title} for title in doc_mentions]
    else:
        # Comparison language, but the question doesn't literally name two
        # document titles (e.g. it refers to entities *inside* the documents,
        # like a company name, rather than the filename). Guessing which two
        # of N documents are meant is unreliable, so instead pin one
        # sub-query per document *in the given scope* - each retrieval is
        # scoped to a single source, which is the actual fix for the
        # single-hop ceiling, and synthesis still combines them into one
        # answer. Capped so a large scope doesn't fan out unboundedly.
        # (The pipeline then routes this fan-out down to the documents that are
        # actually relevant, so every scoped title is a candidate here.)
        sub_queries = [{"question": question, "doc_hint": title} for title in titles] or [
            {"question": question, "doc_hint": None}
        ]
        return {"mode": "heuristic_decompose", "sub_queries": sub_queries, "fanout": True}
    return {"mode": "heuristic_decompose", "sub_queries": sub_queries}


def relevant_titles(question, titles_to_ids):
    """Which of the in-scope documents is this question really about?

    Searches all in-scope documents once, reranks, and keeps every document that has a
    chunk scoring at least ROUTE_MIN_RELATIVE_SCORE of the best chunk (at most
    ROUTE_MAX_DOCS, most relevant first). Without this, a comparison question with no
    explicit document names would fan out to every document and drown the answer in
    irrelevant sources."""
    if not titles_to_ids:
        return []
    id_to_title = {i: t for t, i in titles_to_ids.items()}
    candidates = retrieval.hybrid_search(question, doc_filter=set(titles_to_ids.values()))
    ranked = reranker.score(question, candidates)[:ROUTE_POOL]
    if not ranked:
        return []
    best = ranked[0]["rerank_score"]
    keep = []
    for chunk in ranked:
        title = id_to_title.get(chunk["doc_id"])
        if title and title not in keep and chunk["rerank_score"] >= ROUTE_MIN_RELATIVE_SCORE * best:
            keep.append(title)
    return keep[:ROUTE_MAX_DOCS]


def _llm_plan(question, titles):
    system = (
        "You are a retrieval query planner for a document QA system. Given a user "
        "question and the list of available document titles, decide if it can be "
        "answered from a single retrieval pass, or needs decomposing into sub-questions "
        "(e.g. comparison/synthesis questions spanning documents). "
        "Reply with ONLY JSON: "
        '{"mode": "single"|"decompose", "sub_queries": [{"question": str, "doc_hint": str|null}]}. '
        "doc_hint should be one of the given document titles, or null if the sub-question "
        "isn't tied to one specific document. For 'single' mode, return exactly one sub_query "
        "identical to the original question."
    )
    user = f"Available documents: {titles}\n\nQuestion: {question}"
    return llm_client.complete_json(system, user, max_tokens=500)


def plan(question, titles):
    """titles: the document titles this question is allowed to be planned
    against. Callers decide the scope - pass every currently-ingested title
    for normal use, or a specific subset (e.g. the eval harness's sample
    corpus) to guarantee the planner can't wander outside it."""
    is_complex, _ = _looks_multi_hop(question, titles)

    if not is_complex:
        return {"mode": "single", "sub_queries": [{"question": question, "doc_hint": None}], "source": "heuristic-gate"}

    if config.LLM_ENABLED:
        try:
            result = _llm_plan(question, titles)
            result["source"] = "llm"
            return result
        except llm_client.LLMError:
            pass  # fall through to heuristic

    result = _heuristic_plan(question, titles)
    result["source"] = "heuristic-fallback"
    return result