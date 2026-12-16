"""Multi-document routing: comparison questions search only the documents they are about."""
from pathlib import Path

import pytest

from app import db, ingestion, planner, pipeline, retrieval

DOCS = {
    "Northwind_Handbook": "Employees give two months notice when resigning. Annual leave is 25 days. Sick leave is 10 days.\n\n" * 4,
    "Northwind_SLA": "Customers give ninety days notice to terminate the agreement. Uptime commitment is 99.9 percent monthly.\n\n" * 4,
    "Northwind_Roadmap": "The mobile app launches in May. Marcus Webb leads the mobile team and the roadmap goal.\n\n" * 4,
}


@pytest.fixture()
def corpus(tmp_path):
    db.init_db()
    for name, text in DOCS.items():
        path = tmp_path / f"{name}.txt"
        path.write_text(text)
        doc_id, title, rows = ingestion.ingest_document(path, path.name)
        db.insert_document(doc_id, path.name, title, len(rows))
        db.insert_chunks(rows)
    retrieval.build_index()
    return {d["title"]: d["id"] for d in db.list_documents("public")}


def _run(question):
    planned, done = None, None
    for ev in pipeline.run(question):
        if ev.get("stage") == "planned":
            planned = ev
        done = ev
    return planned, done


def test_shared_prefix_is_not_a_document_mention():
    titles = list(DOCS)
    assert planner._mentioned_doc_titles("Compare the notice periods", titles) == []
    assert planner._mentioned_doc_titles("Compare Northwind_SLA and Northwind_Handbook", titles) == ["Northwind_Handbook", "Northwind_SLA"]


def test_comparison_is_routed_to_relevant_documents(corpus):
    planned, done = _run("Compare the resignation notice for employees with the customer termination notice")
    titles = {s.get("doc_title") or s.get("title") for s in done["sources"]}
    assert titles == {"Northwind_Handbook", "Northwind_SLA"}
    assert len(planned["sub_queries"]) == 2


def test_comparison_inside_one_document_collapses_to_one_pass(corpus):
    planned, done = _run("Compare annual leave and sick leave")
    assert len(planned["sub_queries"]) == 1
    assert {s.get("doc_title") or s.get("title") for s in done["sources"]} == {"Northwind_Handbook"}


def test_relevant_titles_never_exceeds_cap(corpus):
    assert len(planner.relevant_titles("notice period", corpus)) <= planner.ROUTE_MAX_DOCS