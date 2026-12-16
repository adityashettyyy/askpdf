import json


def sse_events(text):
    out = []
    for block in text.strip().split("\n\n"):
        data = [l for l in block.split("\n") if l.startswith("data: ")]
        if data:
            out.append(json.loads(data[0][6:]))
    return out


def test_health_and_status(client):
    assert client.get("/api/health").json() == {"ok": True}
    s = client.get("/api/status").json()
    assert s["llm_enabled"] is False and s["retrieval_ready"] is False


def test_query_without_documents_is_rejected(client):
    assert client.post("/api/query", json={"question": "hi"}).status_code == 400


def test_upload_query_delete_roundtrip(client):
    body = b"Refunds are issued within 14 days of purchase.\n\nShipping takes 5 business days to arrive."
    r = client.post("/api/documents", files={"file": ("policy.txt", body, "text/plain")})
    assert r.status_code == 200 and r.json()["num_chunks"] >= 1
    doc_id = r.json()["id"]

    resp = client.post("/api/query", json={"question": "How many days for refunds?"})
    events = sse_events(resp.text)
    stages = [e["stage"] for e in events]
    assert stages[0] == "planning" and stages[-1] == "done"
    done = events[-1]
    assert done["sources"] and "14 days" in done["sources"][0]["text"]

    assert client.get("/api/traces").json()[0]["question"] == "How many days for refunds?"
    assert client.delete(f"/api/documents/{doc_id}").status_code == 200
    assert client.get("/api/documents").json() == []


def test_upload_rejects_bad_type_empty_and_oversize(client):
    assert client.post("/api/documents", files={"file": ("x.exe", b"abc", "application/octet-stream")}).status_code == 400
    assert client.post("/api/documents", files={"file": ("e.txt", b"   ", "text/plain")}).status_code == 422
    big = b"a " * (1024 * 1024)  # 2 MB > MAX_UPLOAD_MB=1
    assert client.post("/api/documents", files={"file": ("big.txt", big, "text/plain")}).status_code == 413


def test_upload_filename_cannot_escape_uploads_dir(client):
    from app import config
    r = client.post("/api/documents", files={"file": ("../../evil.txt", b"Some harmless text content here.", "text/plain")})
    assert r.status_code == 200
    assert all(p.resolve().parent == config.UPLOADS_DIR for p in config.UPLOADS_DIR.iterdir() if p.is_file())


def test_corrupt_pdf_returns_422_and_leaves_no_file(client):
    from app import config
    before = set(config.UPLOADS_DIR.iterdir())
    r = client.post("/api/documents", files={"file": ("bad.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422
    assert set(config.UPLOADS_DIR.iterdir()) == before


def test_multi_document_comparison_uses_every_document(loaded):
    q = "Compare the termination notice periods in the Vendor_A_Agreement and Vendor_B_Agreement"
    done = sse_events(loaded.post("/api/query", json={"question": q}).text)[-1]
    titles = {s["doc_title"] for s in done["sources"]}
    assert {"Vendor_A_Agreement", "Vendor_B_Agreement"} <= titles
    assert len(done["sub_queries"]) >= 2


def test_sample_eval_runs_and_reports_perfect_retrieval(loaded):
    r = loaded.post("/api/eval/run?eval_set_id=sample").json()
    assert "error" not in r
    assert r["summary"]["num_questions"] == 12
    assert r["summary"]["retrieval_precision_at_5_after_rerank"] == 1.0
    assert r["summary"]["mrr"] > 0.6
    assert all(q["evidence_rank"] for q in r["per_question"])
    assert loaded.get("/api/eval/history?eval_set_id=sample").json()


def test_eval_without_sample_loaded_gives_helpful_error(client):
    client.post("/api/documents", files={"file": ("a.txt", b"Some unrelated content for testing.", "text/plain")})
    assert "Sample benchmark isn't loaded" in client.post("/api/eval/run").json()["error"]


def test_custom_eval_set_lifecycle(loaded):
    docs = loaded.get("/api/documents").json()
    cands = loaded.post("/api/eval/generate-candidates", json={"doc_ids": [docs[0]["id"]]}).json()["candidates"]
    assert cands
    saved = loaded.post("/api/eval/save-custom-set", json={"name": "My Set", "questions": cands}).json()
    assert saved["id"] == "my-set"
    assert any(s["id"] == "my-set" and s["loaded"] for s in loaded.get("/api/eval/sets").json())
    assert "error" not in loaded.post("/api/eval/run?eval_set_id=my-set").json()
    assert loaded.delete("/api/eval/sets/my-set").status_code == 200
    assert loaded.delete("/api/eval/sets/sample").status_code == 400


def test_candidate_generation_scales_and_is_deduplicated(client):
    para = "\n\n".join(f"Section {i}: the {w} policy requires approval from the {w} committee within {i+2} days of submission." * 3
                        for i, w in enumerate(["travel", "security", "expense", "hiring", "vendor", "privacy", "safety", "audit", "training", "leave"]))
    r = client.post("/api/documents", files={"file": ("big.txt", para.encode(), "text/plain")}).json()
    out = client.post("/api/eval/generate-candidates", json={"doc_ids": [r["id"]]}).json()
    qs = [c["question"] for c in out["candidates"]]
    assert len(qs) == len(set(q.lower() for q in qs))
    assert 1 <= len(qs) <= 24