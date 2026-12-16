import json

import pytest

from app import config, llm_client, question_gen


def sse_events(text):
    out = []
    for block in text.strip().split("\n\n"):
        data = [l for l in block.split("\n") if l.startswith("data: ")]
        if data:
            out.append(json.loads(data[0][6:]))
    return out


def test_query_can_be_scoped_to_selected_documents(loaded):
    docs = {d["title"]: d["id"] for d in loaded.get("/api/documents").json()}
    r = loaded.post("/api/query", json={"question": "What is the uptime commitment?", "doc_ids": [docs["Vendor_B_Agreement"]]})
    done = sse_events(r.text)[-1]
    assert done["sources"] and {s["doc_title"] for s in done["sources"]} == {"Vendor_B_Agreement"}


def test_traces_endpoint_returns_history_with_limit(loaded):
    for q in ("uptime?", "notice period?", "stipend?"):
        loaded.post("/api/query", json={"question": q})
    assert len(loaded.get("/api/traces?limit=2").json()) == 2
    assert loaded.get("/api/traces").json()[0]["question"] == "stipend?"


def test_rate_limit_returns_429_with_retry_after(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 3)
    client.post("/api/documents/load-sample")
    codes = [client.post("/api/query", json={"question": "uptime?"}).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    assert client.post("/api/query", json={"question": "x"}).headers["retry-after"] == "60"
    assert client.get("/api/health").status_code == 200  # cheap endpoints unaffected


def test_rate_limit_can_be_disabled(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 0)
    client.post("/api/documents/load-sample")
    assert all(client.post("/api/query", json={"question": "uptime?"}).status_code == 200 for _ in range(6))


CHUNK = {"doc_title": "D", "chunk_index": 0, "text": "The interrupt controller handles timer interrupts and page-fault interrupts."}


def test_generic_short_snippets_are_rejected(monkeypatch):
    monkeypatch.setattr(llm_client, "complete_json", lambda *a, **k: {"question": "What?", "evidence_snippet": "interrupt"})
    with pytest.raises(question_gen.TooShortSnippet):
        question_gen._llm_candidate(CHUNK)


def test_distinctive_verbatim_snippet_is_accepted(monkeypatch):
    snippet = "handles timer interrupts and page-fault interrupts"
    monkeypatch.setattr(llm_client, "complete_json", lambda *a, **k: {"question": "Which interrupts does the controller handle?", "evidence_snippet": snippet})
    assert question_gen._llm_candidate(CHUNK)["expected_source_contains"] == snippet