from . import db, llm_client, config

MAX_CHUNKS_PER_DOC = 2
MAX_CANDIDATES = 10


class NonVerbatimSnippet(Exception):
    """Raised when the model returned a snippet that isn't an exact
    substring of the passage - caught by the caller and recorded as a
    skip reason, never silently discarded without a trace."""
    def __init__(self, snippet):
        self.snippet = snippet
        super().__init__(f"model returned a non-verbatim snippet: {snippet!r}")


def _offline_candidate(chunk):
    snippet = chunk["text"][:80].strip()
    return {
        "question": f"What does {chunk['doc_title']} say at the start of chunk {chunk['chunk_index']}?",
        "doc_title": chunk["doc_title"],
        "chunk_index": chunk["chunk_index"],
        "expected_source_contains": snippet,
        "source_preview": chunk["text"][:300],
    }


def _llm_candidate(chunk):
    system = (
        "You write evaluation questions for a document-QA system, from a single passage. "
        "Given the passage, write ONE realistic, concise question (under 15 words) that this "
        "passage directly answers, and a short evidence snippet (under 15 words) copied "
        "VERBATIM, character-for-character, from the passage - not paraphrased, not summarized. "
        "The snippet must be an exact substring of the passage. Keep both fields short - this "
        "reply must fit comfortably in a small number of tokens. "
        'Reply with ONLY JSON: {"question": str, "evidence_snippet": str}.'
    )
    user = f"Document: {chunk['doc_title']}\n\nPassage:\n{chunk['text']}"
    # 400, not 200: a question + a 15-word quoted snippet is short, but 200
    # tokens left too little headroom and models were getting cut off
    # mid-string before closing the JSON, which then failed to parse.
    result = llm_client.complete_json(system, user, max_tokens=400)  # raises llm_client.LLMError on request failure
    snippet = (result.get("evidence_snippet") or "").strip()
    if not snippet or snippet.lower() not in chunk["text"].lower():
        raise NonVerbatimSnippet(snippet)  # NEVER `return None` here - see module docstring
    return {
        "question": result["question"],
        "doc_title": chunk["doc_title"],
        "chunk_index": chunk["chunk_index"],
        "expected_source_contains": snippet,
        "source_preview": chunk["text"][:300],
    }


def generate_candidates(doc_ids):
    doc_id_set = set(doc_ids)
    chunks = [c for c in db.all_chunks() if c["doc_id"] in doc_id_set]
    if not chunks:
        return {"candidates": [], "skipped": []}

    # spread picks across documents rather than front-loading one doc's chunks
    by_doc = {}
    for c in chunks:
        by_doc.setdefault(c["doc_id"], []).append(c)

    picked = []
    for doc_chunks in by_doc.values():
        step = max(1, len(doc_chunks) // MAX_CHUNKS_PER_DOC)
        picked.extend(doc_chunks[::step][:MAX_CHUNKS_PER_DOC])

    candidates = []
    skipped = []
    for chunk in picked[:MAX_CANDIDATES]:
        if not config.LLM_ENABLED:
            candidates.append(_offline_candidate(chunk))
            continue
        try:
            candidates.append(_llm_candidate(chunk))
        except llm_client.LLMError as e:
            skipped.append({
                "doc_title": chunk["doc_title"],
                "chunk_index": chunk["chunk_index"],
                "reason": f"LLM request failed: {e}",
            })
        except NonVerbatimSnippet as e:
            skipped.append({
                "doc_title": chunk["doc_title"],
                "chunk_index": chunk["chunk_index"],
                "reason": f"Model didn't quote verbatim (got: {e.snippet[:80]!r}) - discarded rather than kept",
            })

    return {"candidates": candidates, "skipped": skipped}