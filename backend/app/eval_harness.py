import json
import re
import time
from pathlib import Path
from statistics import mean

from . import retrieval, pipeline, config, db

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
QA_SET_PATH = EVAL_DIR / "qa_set.json"
SAMPLE_CORPUS_DIR = EVAL_DIR / "sample_corpus"
CUSTOM_DIR = EVAL_DIR / "custom"
RESULTS_DIR = EVAL_DIR / "results"
CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

SAMPLE_SET_ID = "sample"
_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _slugify(name):
    slug = _SLUG_RE.sub("-", (name or "").strip().lower()).strip("-")
    return slug or "eval-set"


def _custom_set_path(eval_set_id):
    return CUSTOM_DIR / f"{_slugify(eval_set_id)}.json"


def _results_path(eval_set_id):
    return RESULTS_DIR / f"report_{_slugify(eval_set_id)}.json"


def _history_path(eval_set_id):
    return RESULTS_DIR / f"history_{_slugify(eval_set_id)}.json"


MAX_HISTORY_RUNS = 50
REGRESSION_THRESHOLD = 0.10
_TRACKED_METRICS = [
    "retrieval_precision_at_5_before_rerank",
    "retrieval_precision_at_5_after_rerank",
    "verified_rate",
]


def _append_history(eval_set_id, summary):
    path = _history_path(eval_set_id)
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


def list_history(eval_set_id):
    """Every past run's summary for this eval set, oldest first. Used by
    the frontend to draw a trend rather than just the single latest run."""
    path = _history_path(eval_set_id)
    if not path.exists():
        return []
    return json.loads(path.read_text())


def _load_eval_set(eval_set_id):
    if eval_set_id == SAMPLE_SET_ID:
        if not QA_SET_PATH.exists():
            return None
        return {
            "id": SAMPLE_SET_ID,
            "name": "AskPDF Sample Benchmark",
            "questions": json.loads(QA_SET_PATH.read_text()),
        }
    path = _custom_set_path(eval_set_id)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _contains(chunks, needle):
    needle_l = needle.lower()
    return any(needle_l in c["text"].lower() for c in chunks)


def _resolve_eval_scope(eval_set_id, questions):
    wanted_titles = {q["doc_title"] for q in questions if q.get("doc_title") and q["doc_title"] != "comparison"}
    if not wanted_titles and eval_set_id == SAMPLE_SET_ID:
        wanted_titles = {p.stem for p in SAMPLE_CORPUS_DIR.glob("*.txt")}

    ingested = {d["title"]: d["id"] for d in db.list_documents()}
    doc_ids = {ingested[t] for t in wanted_titles if t in ingested}
    missing = sorted(wanted_titles - set(ingested.keys()))
    return doc_ids, missing


def list_eval_sets():
    sets = []
    sample = _load_eval_set(SAMPLE_SET_ID)
    if sample:
        _, missing = _resolve_eval_scope(SAMPLE_SET_ID, sample["questions"])
        sets.append({
            "id": SAMPLE_SET_ID,
            "name": sample["name"],
            "kind": "sample",
            "num_questions": len(sample["questions"]),
            "loaded": not missing,
            "missing_documents": missing,
        })
    for path in sorted(CUSTOM_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        _, missing = _resolve_eval_scope(data["id"], data["questions"])
        sets.append({
            "id": data["id"],
            "name": data.get("name", data["id"]),
            "kind": "custom",
            "num_questions": len(data["questions"]),
            "loaded": not missing,
            "missing_documents": missing,
        })
    return sets


def save_custom_set(name, questions):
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
    _custom_set_path(eval_set_id).write_text(json.dumps(data, indent=2))
    return eval_set_id


def delete_custom_set(eval_set_id):
    path = _custom_set_path(eval_set_id)
    if path.exists():
        path.unlink()
    results = _results_path(eval_set_id)
    if results.exists():
        results.unlink()


def run_evaluation(eval_set_id=SAMPLE_SET_ID):
    eval_set = _load_eval_set(eval_set_id)
    if not eval_set:
        return {"error": f"Evaluation set '{eval_set_id}' not found."}

    questions = eval_set["questions"]
    if not questions:
        return {"error": f"'{eval_set['name']}' has no questions."}
    if not retrieval.is_ready():
        return {"error": "No documents ingested - load some documents before running an evaluation."}

    doc_ids, missing_titles = _resolve_eval_scope(eval_set_id, questions)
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

        result = None
        for event in pipeline.run(qa["question"], doc_filter_ids=doc_ids):
            if event["stage"] == "done":
                result = event

        after_hit = _contains(result["sources"], qa["expected_source_contains"])
        elapsed_ms = round((time.time() - t0) * 1000, 1)

        per_question.append({
            "id": qa["id"],
            "question": qa["question"],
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
        "verified_rate": round(sum(q["faithfulness_verdict"] == "VERIFIED" for q in per_question) / n, 3),
        "unsupported_rate": round(sum(q["faithfulness_verdict"] == "UNSUPPORTED" for q in per_question) / n, 3),
        "avg_latency_ms": round(mean(q["latency_ms"] for q in per_question), 1),
        "faithfulness_method": per_question[0]["faithfulness_method"] if per_question else None,
    }

    summary["generated_at"] = time.time()
    history = _append_history(eval_set_id, summary)
    previous_summary = history[-2] if len(history) >= 2 else None
    regressions = _detect_regression(previous_summary, summary)

    report = {
        "summary": summary,
        "per_question": per_question,
        "generated_at": summary["generated_at"],
        "regressions": regressions,
        "previous_run": previous_summary,
    }
    _results_path(eval_set_id).write_text(json.dumps(report, indent=2))
    return report


def latest_results(eval_set_id=SAMPLE_SET_ID):
    path = _results_path(eval_set_id)
    if not path.exists():
        return {"error": "No eval run yet for this set."}
    return json.loads(path.read_text())