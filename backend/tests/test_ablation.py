import json
from pathlib import Path

import pytest

from app import ablation, db, ingestion, retrieval

EVAL = Path(__file__).resolve().parent.parent / "eval"
norm = lambda s: " ".join(s.lower().split())


def test_benchmark_has_40_valid_labelled_questions():
    qa = json.loads((EVAL / "benchmark_qa.json").read_text())
    assert len(qa) == 40 and len({q["id"] for q in qa}) == 40
    for q in qa:
        text = norm((EVAL / "benchmark_corpus" / f"{q['doc_title']}.txt").read_text())
        snippet = norm(q["expected_source_contains"])
        assert text.count(snippet) == 1, f"{q['id']}: evidence must appear exactly once"
        assert len(snippet) >= 25, f"{q['id']}: evidence too generic"


@pytest.fixture()
def bench(client):
    for p in sorted((EVAL / "benchmark_corpus").glob("*.txt")):
        d, t, rows = ingestion.ingest_document(p, p.name)
        db.insert_document(d, p.name, t, len(rows))
        db.insert_chunks(rows)
    retrieval.build_index()
    return json.loads((EVAL / "benchmark_qa.json").read_text())


def test_single_retriever_modes_and_validation(bench):
    q = "How long is an access token valid?"
    assert retrieval.hybrid_search(q, mode="bm25") and retrieval.hybrid_search(q, mode="vector")
    with pytest.raises(ValueError):
        retrieval.hybrid_search(q, mode="nonsense")


def test_ablation_reports_all_configs_with_sane_metrics(bench):
    rows = ablation.run(bench)
    assert [r["config"] for r in rows] == ["bm25", "vector", "hybrid", "hybrid_rerank"]
    for r in rows:
        assert r["n"] == 40
        assert r["recall_at_1"] <= r["recall_at_3"] <= r["recall_at_5"] <= 1
        lo, hi = r["recall_at_5_ci95"]
        assert 0 <= lo <= r["recall_at_5"] <= hi <= 1
        assert 0 < r["mrr"] <= 1
    # regression guard: the full pipeline should find the evidence for the large majority of questions
    assert rows[-1]["recall_at_5"] >= 0.85


def test_chunk_size_option_changes_granularity(client):
    p = EVAL / "benchmark_corpus" / "Orbit_Cloud_SLA.txt"
    coarse = ingestion.ingest_document(p, p.name)[2]
    fine = ingestion.ingest_document(p, p.name, chunk_chars=450)[2]
    assert len(fine) > len(coarse)