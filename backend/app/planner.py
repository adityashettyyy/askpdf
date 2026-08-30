import re
from . import llm_client, config

COMPARISON_WORDS = {"compare", "comparison", "versus", "vs", "vs.", "difference", "differences",
                     "contrast", "across", "both", "each of", "relative to"}


def _mentioned_doc_titles(question, titles):
    q_lower = question.lower()
    return [t for t in titles if t.lower() in q_lower or _fuzzy_contains(q_lower, t.lower())]


def _fuzzy_contains(haystack, needle):
    # loose match on the first significant word of a title, so "the SLA doc"
    # matches a title like "SLA_Agreement_2024"
    first_word = re.split(r"[\s_\-]+", needle)[0]
    return len(first_word) > 3 and first_word in haystack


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
        scoped_titles = titles[:4]
        sub_queries = [{"question": question, "doc_hint": title} for title in scoped_titles] or [
            {"question": question, "doc_hint": None}
        ]
    return {"mode": "heuristic_decompose", "sub_queries": sub_queries}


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