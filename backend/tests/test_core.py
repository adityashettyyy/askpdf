from app import faithfulness, ingestion, planner, reranker, retrieval


def test_chunking_respects_target_and_keeps_code_blocks_whole():
    text = "Para one.\n\n" + ("word " * 400) + "\n\n```py\nprint('x')\n```\n\nTail paragraph here, long enough."
    chunks = ingestion.chunk_page(text, target=300, overlap=50)
    assert len(chunks) > 1
    assert any("```py\nprint('x')\n```" in c for c in chunks)  # fenced block never split


def test_rrf_prefers_items_ranked_high_in_both_lists():
    fused = retrieval.reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]])
    assert [d for d, _ in fused][:2] == ["a", "b"] or [d for d, _ in fused][:2] == ["b", "a"]
    assert fused[-1][0] in {"c", "d"}


def test_tokenizer_strips_punctuation_but_keeps_decimals():
    toks = retrieval._tokenize("Uptime of 99.9%, (twelve) months.")
    assert "99.9" in toks and "uptime" in toks and "twelve" in toks and "months" in toks


def test_planner_single_vs_multihop():
    titles = ["Vendor_A_Agreement", "Vendor_B_Agreement"]
    single = planner.plan("What is the uptime?", titles)
    assert single["mode"] == "single" and len(single["sub_queries"]) == 1
    multi = planner.plan("Compare the uptime of Vendor_A_Agreement and Vendor_B_Agreement", titles)
    assert len(multi["sub_queries"]) == 2


def test_faithfulness_lexical_flags_unsupported_claims():
    ctx = "The uptime commitment is 99.9 percent per month."
    good = faithfulness._lexical_overlap_check("The uptime commitment is 99.9 percent.", ctx)
    bad = faithfulness._lexical_overlap_check("Zebras migrate across savannah plains annually.", ctx)
    assert good["verdict"] == "VERIFIED"
    assert bad["verdict"] == "UNSUPPORTED" and bad["flagged"]


def test_reranker_orders_by_relevance():
    chunks = [
        {"id": "1", "text": "Cafeteria menu and lunch hours.", "fusion_score": 0.01},
        {"id": "2", "text": "Termination requires 90 days written notice.", "fusion_score": 0.01},
    ]
    out = reranker.rerank("termination notice days", chunks, keep_k=2)
    assert out[0]["id"] == "2"


def test_doc_filter_applied_before_ranking(loaded):
    docs = {d["title"]: d["id"] for d in loaded.get("/api/documents").json()}
    only_b = retrieval.hybrid_search("uptime", doc_filter={docs["Vendor_B_Agreement"]})
    assert only_b and all(c["doc_id"] == docs["Vendor_B_Agreement"] for c in only_b)