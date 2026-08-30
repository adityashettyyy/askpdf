import time
import uuid
from . import planner, retrieval, reranker, generation, faithfulness, db, config


def run(question, doc_filter_ids=None):
    t0 = time.time()
    trace_id = str(uuid.uuid4())[:8]

    all_documents = db.list_documents()
    if doc_filter_ids:
        scoped_documents = [d for d in all_documents if d["id"] in set(doc_filter_ids)]
    else:
        scoped_documents = all_documents
    scoped_titles = [d["title"] for d in scoped_documents]
    titles_to_ids = {d["title"]: d["id"] for d in scoped_documents}

    yield {"stage": "planning", "detail": "Deciding whether this needs one lookup or several"}
    plan = planner.plan(question, scoped_titles)
    sub_queries = plan["sub_queries"]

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
        elif doc_filter_ids:
            doc_filter = set(doc_filter_ids)
        else:
            doc_filter = None

        candidates = retrieval.hybrid_search(sq["question"], doc_filter=doc_filter)
        yield {"stage": "retrieved", "detail": f"{len(candidates)} candidates from hybrid search", "count": len(candidates)}

        top_chunks = reranker.rerank(sq["question"], candidates)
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

    db.log_trace(trace_id, question, result["sub_queries"], final_answer, verdict["verdict"], dedup_sources, latency_ms)

    yield {"stage": "done", **result}