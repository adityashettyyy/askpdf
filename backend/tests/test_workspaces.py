import json
import time

import pytest

from app import config, db, main as main_module, retrieval

A = {"X-Workspace-Id": "workspace-aaaaaaaaaaaaaaaa"}
B = {"X-Workspace-Id": "workspace-bbbbbbbbbbbbbbbb"}
SECRET = b"The launch codename is PROJECT-NIGHTINGALE and the budget is 4.2 million dollars."


def sse_done(text):
    for block in text.strip().split("\n\n"):
        for line in block.split("\n"):
            if line.startswith("data: ") and '"stage": "done"' in line:
                return json.loads(line[6:])


def upload(client, headers, body=SECRET, name="notes.txt"):
    return client.post("/api/documents", files={"file": (name, body, "text/plain")}, headers=headers)


def test_documents_are_private_per_workspace(client):
    assert upload(client, A).status_code == 200
    assert len(client.get("/api/documents", headers=A).json()) == 1
    assert client.get("/api/documents", headers=B).json() == []
    assert client.get("/api/documents").json() == []          # shared public workspace too
    assert client.get("/api/status", headers=B).json()["documents_indexed"] == 0


def test_other_workspace_cannot_search_my_documents(client):
    upload(client, A)
    upload(client, B, b"Cafeteria opens at nine. Lunch is served until two in the afternoon.", "menu.txt")
    done = sse_done(client.post("/api/query", json={"question": "What is the launch codename?"}, headers=B).text)
    assert all("NIGHTINGALE" not in s["text"] for s in done["sources"])
    assert "NIGHTINGALE" not in done["answer"]
    mine = sse_done(client.post("/api/query", json={"question": "What is the launch codename?"}, headers=A).text)
    assert any("NIGHTINGALE" in s["text"] for s in mine["sources"])


def test_workspace_without_documents_cannot_query_others_data(client):
    upload(client, A)
    assert client.post("/api/query", json={"question": "codename?"}, headers=B).status_code == 400


def test_cannot_use_or_delete_foreign_document_ids(client):
    doc_id = upload(client, A).json()["id"]
    upload(client, B, b"Totally different content about gardening and soil acidity levels.", "g.txt")
    r = client.post("/api/query", json={"question": "codename?", "doc_ids": [doc_id]}, headers=B)
    assert r.status_code == 400
    assert client.delete(f"/api/documents/{doc_id}", headers=B).status_code == 404
    assert len(client.get("/api/documents", headers=A).json()) == 1


def test_history_is_private(client):
    upload(client, A)
    upload(client, B, b"Gardening notes about compost, mulch and soil acidity levels in spring.", "g.txt")
    client.post("/api/query", json={"question": "secret question from A"}, headers=A)
    assert [t["question"] for t in client.get("/api/traces", headers=A).json()] == ["secret question from A"]
    assert client.get("/api/traces", headers=B).json() == []
    assert client.get("/api/traces").json() == []


def test_eval_sets_and_results_are_private(client):
    client.post("/api/documents/load-sample", headers=A)
    client.post("/api/documents/load-sample", headers=B)
    docs = client.get("/api/documents", headers=A).json()
    cands = client.post("/api/eval/generate-candidates", json={"doc_ids": [docs[0]["id"]]}, headers=A).json()["candidates"]
    client.post("/api/eval/save-custom-set", json={"name": "A only", "questions": cands}, headers=A)
    assert "a-only" in [s["id"] for s in client.get("/api/eval/sets", headers=A).json()]
    assert "a-only" not in [s["id"] for s in client.get("/api/eval/sets", headers=B).json()]
    client.post("/api/eval/run?eval_set_id=sample", headers=A)
    assert "error" in client.get("/api/eval/results?eval_set_id=sample", headers=B).json()
    assert client.get("/api/eval/history?eval_set_id=sample", headers=B).json() == []


def test_generate_candidates_ignores_foreign_doc_ids(client):
    doc_id = upload(client, A).json()["id"]
    r = client.post("/api/eval/generate-candidates", json={"doc_ids": [doc_id]}, headers=B)
    assert r.status_code == 400


def test_clear_workspace_removes_everything_for_that_workspace_only(client):
    upload(client, A)
    upload(client, B, b"Gardening notes about compost, mulch and soil acidity levels in spring.", "g.txt")
    client.post("/api/query", json={"question": "codename?"}, headers=A)
    assert client.delete("/api/workspace", headers=A).json()["deleted_documents"] == 1
    assert client.get("/api/documents", headers=A).json() == []
    assert client.get("/api/traces", headers=A).json() == []
    assert len(client.get("/api/documents", headers=B).json()) == 1
    assert client.delete("/api/workspace").status_code == 400   # public can't be wiped


def test_per_workspace_document_quota(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_DOCS_PER_WORKSPACE", 2)
    for i in range(2):
        assert upload(client, A, f"Document number {i} has enough words to be indexed properly.".encode(), f"d{i}.txt").status_code == 200
    assert upload(client, A, b"One more document with enough words to index properly.", "d3.txt").status_code == 409
    assert upload(client, B).status_code == 200   # other workspaces unaffected


def test_invalid_and_required_workspace_ids(client, monkeypatch):
    assert client.get("/api/documents", headers={"X-Workspace-Id": "../../etc"}).status_code == 400
    assert client.get("/api/documents", headers={"X-Workspace-Id": "public"}).status_code == 400  # can't claim the shared one
    monkeypatch.setattr(config, "REQUIRE_WORKSPACE_ID", True)
    assert client.get("/api/documents").status_code == 400
    assert client.get("/api/documents", headers=A).status_code == 200
    assert client.get("/api/health").status_code == 200


def test_idle_workspaces_are_purged_but_active_and_public_are_kept(client, monkeypatch):
    upload(client, A)
    upload(client, B, b"Gardening notes about compost, mulch and soil acidity levels in spring.", "g.txt")
    client.post("/api/documents", files={"file": ("p.txt", b"Public workspace document with plenty of words in it.", "text/plain")})
    # make workspace A look 10 days idle
    with db.get_conn() as conn:
        conn.execute("UPDATE documents SET uploaded_at = ? WHERE owner = ?", (time.time() - 10 * 86400, A["X-Workspace-Id"]))
    monkeypatch.setattr(config, "WORKSPACE_TTL_DAYS", 7)
    assert main_module.purge_stale_workspaces() == 1
    assert client.get("/api/documents", headers=A).json() == []
    assert len(client.get("/api/documents", headers=B).json()) == 1
    assert len(client.get("/api/documents").json()) == 1


def test_uploaded_files_are_not_kept_on_disk(client):
    upload(client, A)
    assert [p for p in config.UPLOADS_DIR.iterdir() if p.is_file() and p.name != ".gitkeep"] == []


def test_empty_filter_matches_nothing_in_retrieval(client):
    upload(client, A)
    assert retrieval.hybrid_search("codename", doc_filter=set()) == []
    assert retrieval.hybrid_search("codename", doc_filter=None)


def test_old_database_is_migrated(client):
    import sqlite3
    config.DB_PATH.unlink()
    conn = sqlite3.connect(config.DB_PATH)
    conn.executescript("CREATE TABLE documents (id TEXT PRIMARY KEY, filename TEXT NOT NULL, title TEXT NOT NULL, num_chunks INTEGER NOT NULL DEFAULT 0, uploaded_at REAL NOT NULL);"
                       "INSERT INTO documents VALUES ('old1','a.txt','a',1,1.0);"
                       "CREATE TABLE query_traces (id TEXT PRIMARY KEY, question TEXT NOT NULL, sub_queries TEXT NOT NULL, answer TEXT NOT NULL, verdict TEXT NOT NULL, sources TEXT NOT NULL, latency_ms REAL NOT NULL, created_at REAL NOT NULL);")
    conn.commit(); conn.close()
    db.init_db()
    assert [d["owner"] for d in db.list_documents()] == ["public"]