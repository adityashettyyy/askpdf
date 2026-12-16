import re
from . import llm_client, config

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_BREAK_RE = re.compile(r"<br\s*/?>|\t|\n|\s\|\s|^\s*\|\s*|\s*\|\s*$|^\s*(?:[-*•]|\d+[.)])\s+", re.MULTILINE)
_CITATION_RE = re.compile(r"\[Source \d+(?:\s*,\s*Source \d+)*\]", re.IGNORECASE)
_MARKUP_RE = re.compile(r"[*_`#>]+")
_TABLE_RULE_RE = re.compile(r"^[\s|:\-]+$")
MAX_CLAIMS = 12


def _split_claims(answer):
    """Break an answer into individually checkable claims.

    Answers are often markdown tables or bullet lists, not prose, so splitting on
    sentence punctuation alone treats a whole table as one claim and makes the
    verification badge look stronger than it is. Cells, bullets and sentences each
    become their own claim; headings, table rules and fragments are dropped."""
    claims = []
    for line in answer.splitlines():
        if _TABLE_RULE_RE.match(line):
            continue
        for part in _BREAK_RE.split(line):
            for sentence in _SENT_SPLIT_RE.split(part or ""):
                text = _MARKUP_RE.sub("", _CITATION_RE.sub("", sentence)).strip(" -:•")
                if len(text.split()) >= 4 and text not in claims:
                    claims.append(text)
    return claims[:MAX_CLAIMS]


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

    return _verdict(supported, len(claims), flagged)


def _verdict(supported, total, flagged):
    ratio = supported / total if total else 0
    if ratio >= 0.95:
        verdict = "VERIFIED"
    elif ratio >= 0.6:
        verdict = "PARTIALLY_SUPPORTED"
    else:
        verdict = "UNSUPPORTED"
    return {"verdict": verdict, "supported": supported, "total": total, "flagged": flagged}


def _llm_check(answer, context_text):
    claims = _split_claims(answer)
    if not claims:
        return {"verdict": "UNVERIFIED", "supported": 0, "total": 0, "flagged": []}
    numbered = "\n".join(f"{i}. {c}" for i, c in enumerate(claims, 1))
    system = (
        "You are a faithfulness judge for a RAG system. You get source text and a numbered list "
        "of claims taken from a generated answer. A claim is unsupported if it adds information "
        "that is not in the sources or contradicts them, including wrong comparisons or "
        "conclusions (for example calling 90 days 'longer' than 3 months). Judge every claim. "
        'Reply with ONLY JSON: {"unsupported": [claim numbers]} - use [] if all are supported.'
    )
    user = f"Sources:\n{context_text}\n\nClaims:\n{numbered}"
    reply = llm_client.complete_json(system, user, max_tokens=400)
    bad = {int(n) for n in reply.get("unsupported", []) if str(n).isdigit() and 1 <= int(n) <= len(claims)}
    flagged = [claims[n - 1] for n in sorted(bad)]
    # Counts are computed here from the claim list rather than trusted from the model.
    return _verdict(len(claims) - len(bad), len(claims), flagged)


def check(answer, chunks):
    context_text = "\n\n".join(c["text"] for c in chunks)
    if not context_text.strip():
        return {"verdict": "UNVERIFIED", "supported": 0, "total": 0, "flagged": [], "method": "no-context"}

    if config.LLM_ENABLED:
        try:
            result = _llm_check(answer, context_text)
            result["method"] = "llm-judge"
            return result
        except (llm_client.LLMError, AttributeError, ValueError, TypeError):
            pass  # fall through to lexical heuristic

    result = _lexical_overlap_check(answer, context_text)
    result["method"] = "lexical-overlap-heuristic"
    return result