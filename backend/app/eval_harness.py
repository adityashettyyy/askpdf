import json
import re
import time
from pathlib import Path
from statistics import mean

from . import retrieval, pipeline, config, db

EVAL_DIR = config.EVAL_DIR
QA_SET_PATH = EVAL_DIR / "qa_set.json"
SAMPLE_CORPUS_DIR = EVAL_DIR / "sample_corpus"
CUSTOM_DIR = config.EVAL_CUSTOM_DIR     # user-created sets live on the data volume
RESULTS_DIR = config.EVAL_RESULTS_DIR   # run reports + history live on the data volume

SAMPLE_SET_ID = "sample"
_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _slugify(name):
    slug = _SLUG_RE.sub("-", (name or "").strip().lower()).strip("-")
    return slug or "eval-set"


def _owner_dir(base, owner):
    """The shared public workspace keeps the original flat layout (backwards compatible);
    every other workspace gets its own subfolder. `owner` is validated upstream
    (alphanumerics, '-' and '_' only), so it cannot escape `base`."""
    if owner == config.PUBLIC_WORKSPACE:
        return base
    d = base / owner
    d.mkdir(parents=True, exist_ok=True)
    return d


def _custom_set_path(eval_set_id, owner=config.PUBLIC_WORKSPACE):
    return _owner_dir(CUSTOM_DIR, owner) / f"{_slugify(eval_set_id)}.json"


def _results_path(eval_set_id, owner=config.PUBLIC_WORKSPACE):
    return _owner_dir(RESULTS_DIR, owner) / f"report_{_slugify(eval_set_id)}.json"


def _history_path(eval_set_id, owner=config.PUBLIC_WORKSPACE):
    return _owner_dir(RESULTS_DIR, owner) / f"history_{_slugify(eval_set_id)}.json"


def purge_owner_files(owner):
    """Delete a workspace's saved eval sets and results (no-op for the public workspace)."""
    import shutil
    if owner == config.PUBLIC_WORKSPACE:
        return
    for base in (CUSTOM_DIR, RESULTS_DIR):
        shutil.rmtree(base / owner, ignore_errors=True)


MAX_HISTORY_RUNS = 50
REGRESSION_THRESHOLD = 0.10
_TRACKED_METRICS = [
    "mrr",
    "retrieval_precision_at_5_before_rerank",
    "retrieval_precision_at_5_after_rerank",
    "verified_rate",
]


def _append_history(eval_set_id, summary, owner=config.PUBLIC_WORKSPACE):
    path = _history_path(eval_set_id, owner)
    history = json.loads(path.read_text()) if path.exists() else []
    history.append(summary)
    history = history[-MAX_HISTORY_RUNS:]
    path.write_text(json.dumps(history, indent=2))
    return history


def _detect_regression(previous_summary, current_summary):
    if not previous_summary:
        return []
    flags = []
    for metric in _TRACKED_METRICS:
        prev_val = previous_summary.get(metric)
        cur_val = current_summary.get(metric)
        if prev_val is None or cur_val is None:
            continue
        drop = round(prev_val - cur_val, 3)
        if drop >= REGRESSION_THRESHOLD:
            flags.append({"metric": metric, "previous": prev_val, "current": cur_val, "drop": drop})
    return flags


def list_history(eval_set_id, owner=config.PUBLIC_WORKSPACE):
    """Every past run's summary for this eval set, oldest first. Used by
    the frontend to draw a trend rather than just the single latest run."""
    path = _history_path(eval_set_id, owner)
    if not path.exists():
        return []
    return json.loads(path.read_text())


def _load_eval_set(eval_set_id, owner=config.PUBLIC_WORKSPACE):
    if eval_set_id == SAMPLE_SET_ID:
        if not QA_SET_PATH.exists():
            return None
        return {
            "id": SAMPLE_SET_ID,
            "name": "AskPDF Sample Benchmark",
            "questions": json.loads(QA_SET_PATH.read_text()),
        }
    path = _custom_set_path(eval_set_id, owner)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _norm(text):
    # Collapse all whitespace so evidence phrases that wrap across a line
    # break in the source (hard-wrapped .txt, PDF line breaks) still match.
    return " ".join((text or "").lower().split())


def _first_rank(chunks, needle):
    """1-based position of the first chunk containing the evidence, else None."""
    needle_n = _norm(needle)
    for i, c in enumerate(chunks, start=1):
        if needle_n in _norm(c["text"]):
            return i
    return None


def _contains(chunks, needle):
    needle_n = _norm(needle)
    return any(needle_n in _norm(c["text"]) for c in chunks)


def _resolve_eval_scope(eval_set_id, questions, owner=config.PUBLIC_WORKSPACE):
    wanted_titles = {q["doc_title"] for q in questions if q.get("doc_title") and q["doc_title"] != "comparison"}
    if not wanted_titles and eval_set_id == SAMPLE_SET_ID:
        wanted_titles = {p.stem for p in SAMPLE_CORPUS_DIR.glob("*.txt")}

    ingested = {d["title"]: d["id"] for d in db.list_documents(owner)}
    doc_ids = {ingested[t] for t in wanted_titles if t in ingested}
    missing = sorted(wanted_titles - set(ingested.keys()))
    return doc_ids, missing


def list_eval_sets(owner=config.PUBLIC_WORKSPACE):
    sets = []
    sample = _load_eval_set(SAMPLE_SET_ID, owner)
    if sample:
        _, missing = _resolve_eval_scope(SAMPLE_SET_ID, sample["questions"], owner)
        sets.append({
            "id": SAMPLE_SET_ID,
            "name": sample["name"],
            "kind": "sample",
            "num_questions": len(sample["questions"]),
            "loaded": not missing,
            "missing_documents": missing,
        })
    for path in sorted(_owner_dir(CUSTOM_DIR, owner).glob("*.json")):
        data = json.loads(path.read_text())
        _, missing = _resolve_eval_scope(data["id"], data["questions"], owner)
        sets.append({
            "id": data["id"],
            "name": data.get("name", data["id"]),
            "kind": "custom",
            "num_questions": len(data["questions"]),
            "loaded": not missing,
            "missing_documents": missing,
        })
    return sets


def save_custom_set(name, questions, owner=config.PUBLIC_WORKSPACE):
    cleaned = []
    for i, q in enumerate(questions):
        question = (q.get("question") or "").strip()
        doc_title = (q.get("doc_title") or "").strip()
        snippet = (q.get("expected_source_contains") or "").strip()
        if not question or not doc_title or not snippet:
            continue
        cleaned.append({"id": f"c{i+1}", "question": question, "doc_title": doc_title, "expected_source_contains": snippet})

    if not cleaned:
        raise ValueError("No valid questions to save - each needs a question, a document, and an evidence snippet")

    eval_set_id = _slugify(name)
    data = {"id": eval_set_id, "name": (name or "").strip() or eval_set_id, "questions": cleaned}
    _custom_set_path(eval_set_id, owner).write_text(json.dumps(data, indent=2))
    return eval_set_id


def delete_custom_set(eval_set_id, owner=config.PUBLIC_WORKSPACE):
    path = _custom_set_path(eval_set_id, owner)
    if path.exists():
        path.unlink()
    for extra in (_results_path(eval_set_id, owner), _history_path(eval_set_id, owner)):
        if extra.exists():
            extra.unlink()


def run_evaluation(eval_set_id=SAMPLE_SET_ID, owner=config.PUBLIC_WORKSPACE):
    eval_set = _load_eval_set(eval_set_id, owner)
    if not eval_set:
        return {"error": f"Evaluation set '{eval_set_id}' not found."}

    questions = eval_set["questions"]
    if not questions:
        return {"error": f"'{eval_set['name']}' has no questions."}
    if not db.list_documents(owner):
        return {"error": "No documents ingested - load some documents before running an evaluation."}

    doc_ids, missing_titles = _resolve_eval_scope(eval_set_id, questions, owner)
    if missing_titles:
        if eval_set_id == SAMPLE_SET_ID:
            return {
                "error": (
                    "Sample benchmark isn't loaded. This evaluation uses the built-in AskPDF "
                    f"Sample Benchmark, which needs: {', '.join(missing_titles)}. Load the "
                    "benchmark on the Desk tab, or run one of your own evaluation sets instead."
                )
            }
        return {
            "error": (
                f"'{eval_set['name']}' references documents that aren't currently loaded: "
                f"{', '.join(missing_titles)}. Re-upload them, or generate a new evaluation set "
                "from what's currently on your Shelf."
            )
        }

    per_question = []
    for qa in questions:
        t0 = time.time()

        candidates = retrieval.hybrid_search(qa["question"], doc_filter=doc_ids)
        before_hit = _contains(candidates[:5], qa["expected_source_contains"])
        rank = _first_rank(candidates, qa["expected_source_contains"])

        result = None
        for event in pipeline.run(qa["question"], doc_filter_ids=doc_ids, owner=owner):
            if event["stage"] == "done":
                result = event

        after_hit = _contains(result["sources"], qa["expected_source_contains"])
        elapsed_ms = round((time.time() - t0) * 1000, 1)

        per_question.append({
            "id": qa["id"],
            "question": qa["question"],
            "expected_source_contains": qa["expected_source_contains"],
            "evidence_rank": rank,   # position in hybrid results (None = not retrieved at all)
            "retrieval_hit_before_rerank": before_hit,
            "retrieval_hit_after_rerank": after_hit,
            "faithfulness_verdict": result["verdict"]["verdict"],
            "faithfulness_method": result["verdict"]["method"],
            "claims_supported": result["verdict"].get("supported"),
            "claims_total": result["verdict"].get("total"),
            "latency_ms": elapsed_ms,
        })

    n = len(per_question)
    summary = {
        "eval_set_id": eval_set_id,
        "eval_set_name": eval_set["name"],
        "num_questions": n,
        "llm_enabled": config.LLM_ENABLED,
        "retrieval_precision_at_5_before_rerank": round(sum(q["retrieval_hit_before_rerank"] for q in per_question) / n, 3),
        "retrieval_precision_at_5_after_rerank": round(sum(q["retrieval_hit_after_rerank"] for q in per_question) / n, 3),
        "mrr": round(sum((1 / q["evidence_rank"]) if q["evidence_rank"] else 0 for q in per_question) / n, 3),
        "verified_rate": round(sum(q["faithfulness_verdict"] == "VERIFIED" for q in per_question) / n, 3),
        "unsupported_rate": round(sum(q["faithfulness_verdict"] == "UNSUPPORTED" for q in per_question) / n, 3),
        "avg_latency_ms": round(mean(q["latency_ms"] for q in per_question), 1),
        "faithfulness_method": per_question[0]["faithfulness_method"] if per_question else None,
    }

    summary["generated_at"] = time.time()
    history = _append_history(eval_set_id, summary, owner)
    previous_summary = history[-2] if len(history) >= 2 else None
    regressions = _detect_regression(previous_summary, summary)

    report = {
        "summary": summary,
        "per_question": per_question,
        "generated_at": summary["generated_at"],
        "regressions": regressions,
        "previous_run": previous_summary,
    }
    _results_path(eval_set_id, owner).write_text(json.dumps(report, indent=2))
    return report


def latest_results(eval_set_id=SAMPLE_SET_ID, owner=config.PUBLIC_WORKSPACE):
    path = _results_path(eval_set_id, owner)
    if not path.exists():
        return {"error": "No eval run yet for this set."}
    return json.loads(path.read_text())