import time
import uuid
from . import planner, retrieval, reranker, generation, faithfulness, db, config


EVIDENCE_MIN_RELATIVE = 0.6  # drop chunks scoring under 60% of the best chunk for the same sub-question
EVIDENCE_MIN_KEEP = 3


def prune_evidence(chunks):
    """Keep only the passages that are actually about the question; weak tail hits
    (a travel policy for a notice-period question) just clutter the evidence list."""
    if len(chunks) <= EVIDENCE_MIN_KEEP:
        return chunks
    ranked = sorted(chunks, key=lambda c: c["rerank_score"], reverse=True)
    best = ranked[0]["rerank_score"]
    kept = [c for c in ranked if c["rerank_score"] >= EVIDENCE_MIN_RELATIVE * best]
    return kept if len(kept) >= EVIDENCE_MIN_KEEP else ranked[:EVIDENCE_MIN_KEEP]


def run(question, doc_filter_ids=None, owner="public"):
    t0 = time.time()
    trace_id = str(uuid.uuid4())[:8]

    # Only ever consider this workspace's documents, even if the caller passes
    # no explicit filter or ids belonging to someone else.
    all_documents = db.list_documents(owner)
    owner_doc_ids = {d["id"] for d in all_documents}
    if doc_filter_ids:
        doc_filter_ids = set(doc_filter_ids) & owner_doc_ids
        scoped_documents = [d for d in all_documents if d["id"] in doc_filter_ids]
    else:
        doc_filter_ids = owner_doc_ids
        scoped_documents = all_documents
    scoped_titles = [d["title"] for d in scoped_documents]
    titles_to_ids = {d["title"]: d["id"] for d in scoped_documents}

    yield {"stage": "planning", "detail": "Deciding whether this needs one lookup or several"}
    plan = planner.plan(question, scoped_titles)
    sub_queries = plan["sub_queries"]

    if plan.get("fanout"):
        # Comparison wording but no document named: route to the documents the question is actually about.
        relevant = planner.relevant_titles(question, titles_to_ids)
        if len(relevant) >= 2:
            by_title = {sq["doc_hint"]: sq for sq in sub_queries}
            sub_queries = [by_title[t] for t in relevant if t in by_title]
            plan["source"] += "+routed"
        else:
            # The question is about one document (or none stands out): one pass, scoped to it.
            sub_queries = [{"question": question, "doc_hint": relevant[0] if relevant else None}]
            plan["source"] += "+routed-single"

    if len(sub_queries) > 1:
        yield {
            "stage": "planned",
            "detail": f"Split into {len(sub_queries)} sub-questions ({plan['source']})",
            "sub_queries": [sq["question"] for sq in sub_queries],
        }
    else:
        yield {"stage": "planned", "detail": f"Single retrieval pass is enough ({plan['source']})", "sub_queries": [question]}

    sub_answers = []
    all_sources = []
    for i, sq in enumerate(sub_queries):
        label = sq.get("doc_hint") or f"sub-question {i+1}"
        yield {"stage": "retrieving", "detail": f"Searching for: {label}", "sub_query": sq["question"]}

        if sq.get("doc_hint") and sq["doc_hint"] in titles_to_ids:
            doc_filter = {titles_to_ids[sq["doc_hint"]]}
        else:
            doc_filter = set(doc_filter_ids)  # always scoped; may be empty (matches nothing)

        candidates = retrieval.hybrid_search(sq["question"], doc_filter=doc_filter)
        yield {"stage": "retrieved", "detail": f"{len(candidates)} candidates from hybrid search", "count": len(candidates)}

        top_chunks = reranker.rerank(sq["question"], candidates)
        top_chunks = prune_evidence(top_chunks)
        yield {
            "stage": "reranked",
            "detail": f"Kept top {len(top_chunks)} after reranking",
            "sources": [{"doc_title": c["doc_title"], "chunk_index": c["chunk_index"], "score": c["rerank_score"]} for c in top_chunks],
        }

        yield {"stage": "generating", "detail": f"Drafting answer for: {label}"}
        sub_answer_text = generation.answer_sub_query(sq["question"], top_chunks)

        sub_answers.append({"question": sq["question"], "answer": sub_answer_text, "sources": top_chunks})
        all_sources.extend(top_chunks)

    if len(sub_answers) > 1:
        yield {"stage": "synthesizing", "detail": "Combining sub-answers into one response"}
    final_answer = generation.synthesize(question, sub_answers)

    yield {"stage": "verifying", "detail": "Checking every claim traces back to a retrieved source"}
    verdict = faithfulness.check(final_answer, all_sources)

    latency_ms = round((time.time() - t0) * 1000, 1)

    seen = set()
    dedup_sources = []
    for c in all_sources:
        if c["id"] not in seen:
            seen.add(c["id"])
            dedup_sources.append({
                "doc_title": c["doc_title"],
                "chunk_index": c["chunk_index"],
                "page": c.get("page"),
                "score": c["rerank_score"],
                "text": c["text"],
            })

    result = {
        "trace_id": trace_id,
        "question": question,
        "sub_queries": [sq["question"] for sq in sub_queries],
        "answer": final_answer,
        "verdict": verdict,
        "sources": dedup_sources,
        "latency_ms": latency_ms,
        "llm_enabled": config.LLM_ENABLED,
    }

    db.log_trace(trace_id, question, result["sub_queries"], final_answer, verdict["verdict"], dedup_sources, latency_ms, owner=owner)

    yield {"stage": "done", **result}