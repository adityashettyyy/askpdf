from app import faithfulness, pipeline

TABLE = """Comparison
| | Employees | Customers |
|---|---|---|
| Notice | 2 months written notice after probation | 90 days written notice after the first term |
**Key Takeaway** Employees give about the same notice as customers [Source 1]."""


def test_table_answer_is_split_into_several_claims():
    claims = faithfulness._split_claims(TABLE)
    assert len(claims) >= 3
    assert all("|" not in c and "Source 1" not in c for c in claims)


def test_prose_still_splits_by_sentence():
    claims = faithfulness._split_claims("Refunds take five days to arrive. Support is open on weekdays only.")
    assert len(claims) == 2


def test_prune_evidence_drops_weak_tail_but_keeps_minimum():
    chunks = [{"id": i, "rerank_score": s} for i, s in enumerate([0.27, 0.25, 0.2, 0.15, 0.1])]
    assert [c["id"] for c in pipeline.prune_evidence(chunks)] == [0, 1, 2]
    weak = [{"id": 0, "rerank_score": 0.3}, {"id": 1, "rerank_score": 0.01}, {"id": 2, "rerank_score": 0.0}]
    assert len(pipeline.prune_evidence(weak)) == 3