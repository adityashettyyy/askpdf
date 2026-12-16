import os
from concurrent.futures import ThreadPoolExecutor

from . import db, llm_client, config

# Enough questions that one miss isn't a 50-point swing. Overridable via env.
MAX_CHUNKS_PER_DOC = int(os.getenv("EVAL_QUESTIONS_PER_DOC", "8"))
MAX_CANDIDATES = int(os.getenv("EVAL_MAX_CANDIDATES", "24"))
MIN_CHUNK_CHARS = 200      # skip headings / fragments: nothing specific to ask about
MIN_SNIPPET_CHARS = 25     # "Queue length" matches anywhere - too generic to be useful evidence
LLM_WORKERS = 3            # parallel drafting; the client already retries on 429


class NonVerbatimSnippet(Exception):
    """Raised when the model returned a snippet that isn't an exact
    substring of the passage - caught by the caller and recorded as a
    skip reason, never silently discarded without a trace."""
    def __init__(self, snippet):
        self.snippet = snippet
        super().__init__(f"model returned a non-verbatim snippet: {snippet!r}")


class TooShortSnippet(Exception):
    """Evidence snippet is verbatim but too short/generic to be a meaningful test."""
    def __init__(self, snippet):
        self.snippet = snippet
        super().__init__(f"snippet too short to be distinctive: {snippet!r}")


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
        "Given the passage, write ONE realistic, concise question (under 20 words) that this "
        "passage directly answers. The question must be SPECIFIC and self-contained: name the "
        "exact topic, entity or term from the passage, so that a reader with the whole document "
        "could tell which passage it refers to. Never write vague questions like 'What happens "
        "after a failure?' or 'What is this about?'. Also give a short evidence snippet (under 15 words) copied "
        "VERBATIM, character-for-character, from the passage - not paraphrased, not summarized. "
        "The snippet must be an exact substring of the passage and distinctive: a full phrase of at least "
        "25 characters, not a lone common word. Keep both fields short - this "
        "reply must fit comfortably in a small number of tokens. "
        'Reply with ONLY JSON: {"question": str, "evidence_snippet": str}.'
    )
    user = f"Document: {chunk['doc_title']}\n\nPassage:\n{chunk['text']}"
    # 400, not 200: a question + a 15-word quoted snippet is short, but 200
    # tokens left too little headroom and models were getting cut off
    # mid-string before closing the JSON, which then failed to parse.
    result = llm_client.complete_json(system, user, max_tokens=400)  # raises llm_client.LLMError on request failure
    snippet = (result.get("evidence_snippet") or "").strip()
    if not snippet or " ".join(snippet.lower().split()) not in " ".join(chunk["text"].lower().split()):
        raise NonVerbatimSnippet(snippet)  # NEVER `return None` here - see module docstring
    if len(snippet) < MIN_SNIPPET_CHARS:
        raise TooShortSnippet(snippet)
    return {
        "question": result["question"],
        "doc_title": chunk["doc_title"],
        "chunk_index": chunk["chunk_index"],
        "expected_source_contains": snippet,
        "source_preview": chunk["text"][:300],
    }


def generate_candidates(doc_ids):
    doc_id_set = set(doc_ids)
    all_in_scope = [c for c in db.all_chunks() if c["doc_id"] in doc_id_set]
    # prefer substantial passages; fall back to everything for very short documents
    chunks = [c for c in all_in_scope if len(c["text"]) >= MIN_CHUNK_CHARS] or all_in_scope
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

    def draft(chunk):
        if not config.LLM_ENABLED:
            return ("ok", _offline_candidate(chunk))
        try:
            return ("ok", _llm_candidate(chunk))
        except llm_client.LLMError as e:
            return ("skip", {
                "doc_title": chunk["doc_title"],
                "chunk_index": chunk["chunk_index"],
                "reason": f"LLM request failed: {e}",
            })
        except TooShortSnippet as e:
            return ("skip", {
                "doc_title": chunk["doc_title"],
                "chunk_index": chunk["chunk_index"],
                "reason": f"Evidence snippet too generic ({e.snippet!r}) - discarded",
            })
        except NonVerbatimSnippet as e:
            return ("skip", {
                "doc_title": chunk["doc_title"],
                "chunk_index": chunk["chunk_index"],
                "reason": f"Model didn't quote verbatim (got: {e.snippet[:80]!r}) - discarded rather than kept",
            })

    selected = picked[:MAX_CANDIDATES]
    workers = LLM_WORKERS if config.LLM_ENABLED else 1
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(draft, selected))

    candidates, skipped, seen_questions = [], [], set()
    for kind, item in results:
        if kind == "skip":
            skipped.append(item)
        elif item["question"].strip().lower() in seen_questions:
            continue  # drop exact duplicate questions
        else:
            seen_questions.add(item["question"].strip().lower())
            candidates.append(item)

    return {"candidates": candidates, "skipped": skipped}