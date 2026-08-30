import re
from . import llm_client, config

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")


def _split_claims(answer):
    sentences = [s.strip() for s in _SENT_SPLIT_RE.split(answer) if len(s.strip()) > 8]
    return sentences


def _lexical_overlap_check(answer, context_text):
    context_terms = set(_WORD_RE.findall(context_text.lower()))
    claims = _split_claims(answer)
    if not claims:
        return {"verdict": "UNVERIFIED", "supported": 0, "total": 0, "flagged": []}

    flagged = []
    supported = 0
    for claim in claims:
        claim_terms = set(_WORD_RE.findall(claim.lower())) - {"the", "a", "an", "is", "are", "of", "to", "in", "for", "and", "source"}
        if not claim_terms:
            supported += 1
            continue
        overlap_ratio = len(claim_terms & context_terms) / len(claim_terms)
        if overlap_ratio >= 0.4:
            supported += 1
        else:
            flagged.append(claim)

    total = len(claims)
    ratio = supported / total if total else 0
    if ratio >= 0.95:
        verdict = "VERIFIED"
    elif ratio >= 0.6:
        verdict = "PARTIALLY_SUPPORTED"
    else:
        verdict = "UNSUPPORTED"
    return {"verdict": verdict, "supported": supported, "total": total, "flagged": flagged}


def _llm_check(answer, context_text):
    system = (
        "You are a faithfulness judge for a RAG system. Given retrieved source text and a "
        "generated answer, identify which sentences in the answer are directly supported by "
        "the source text and which are not (unsupported = adds information not present in the "
        "sources, even if plausible). Reply with ONLY JSON: "
        '{"verdict": "VERIFIED"|"PARTIALLY_SUPPORTED"|"UNSUPPORTED", "supported": int, "total": int, '
        '"flagged": [str, ...]}. verdict=VERIFIED means every claim is supported, '
        "PARTIALLY_SUPPORTED means most are, UNSUPPORTED means most are not."
    )
    user = f"Sources:\n{context_text}\n\nGenerated answer:\n{answer}"
    return llm_client.complete_json(system, user, max_tokens=600)


def check(answer, chunks):
    context_text = "\n\n".join(c["text"] for c in chunks)
    if not context_text.strip():
        return {"verdict": "UNVERIFIED", "supported": 0, "total": 0, "flagged": [], "method": "no-context"}

    if config.LLM_ENABLED:
        try:
            result = _llm_check(answer, context_text)
            result["method"] = "llm-judge"
            return result
        except llm_client.LLMError:
            pass  # fall through to lexical heuristic

    result = _lexical_overlap_check(answer, context_text)
    result["method"] = "lexical-overlap-heuristic"
    return result
