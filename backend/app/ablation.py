import random

from . import generation, faithfulness, reranker, retrieval, config

CONFIGS = [
    ("bm25", "BM25 only"),
    ("vector", "LSA vector only"),
    ("hybrid", "Hybrid (BM25 + LSA, RRF)"),
    ("hybrid_rerank", "Hybrid + rerank"),
]
KS = (1, 3, 5)


def _norm(text):
    return " ".join((text or "").lower().split())


def ranked_chunks(config_key, question, top_k=config.HYBRID_TOP_K):
    """Full ranking (best first) under one configuration."""
    mode = {"bm25": "bm25", "vector": "vector"}.get(config_key, "hybrid")
    candidates = retrieval.hybrid_search(question, top_k=top_k, mode=mode)
    if config_key == "hybrid_rerank":
        return reranker.score(question, candidates)
    return candidates


def first_rank(chunks, needle):
    needle_n = _norm(needle)
    for i, c in enumerate(chunks, start=1):
        if needle_n in _norm(c["text"]):
            return i
    return None


def bootstrap_ci(values, n_boot=2000, seed=7):
    """95% percentile bootstrap interval for the mean of 0/1 (or any) values."""
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(n_boot))
    return means[int(0.025 * n_boot)], means[int(0.975 * n_boot) - 1]


def run(questions, with_faithfulness=False):
    results = []
    for key, label in CONFIGS:
        ranks, per_q = [], []
        for qa in questions:
            chunks = ranked_chunks(key, qa["question"])
            rank = first_rank(chunks, qa["expected_source_contains"])
            ranks.append(rank)
            per_q.append((qa, chunks))

        n = len(questions)
        row = {"config": key, "label": label, "n": n}
        for k in KS:
            hits = [1 if (r is not None and r <= k) else 0 for r in ranks]
            row[f"recall_at_{k}"] = round(sum(hits) / n, 3)
            if k == 5:
                lo, hi = bootstrap_ci(hits)
                row["recall_at_5_ci95"] = [round(lo, 3), round(hi, 3)]
        row["mrr"] = round(sum((1 / r) if r else 0 for r in ranks) / n, 3)
        row["not_retrieved"] = sum(1 for r in ranks if r is None)

        if with_faithfulness:
            verdicts, ratios, method = [], [], None
            for qa, chunks in per_q:
                top = chunks[:config.RERANK_KEEP_K]
                answer = generation.answer_sub_query(qa["question"], top)
                v = faithfulness.check(answer, top)
                method = v.get("method")
                verdicts.append(v["verdict"] == "VERIFIED")
                ratios.append(v["supported"] / v["total"] if v.get("total") else 0.0)
            row["verified_rate"] = round(sum(verdicts) / n, 3)
            row["supported_claim_ratio"] = round(sum(ratios) / n, 3)
            row["faithfulness_method"] = method
        results.append(row)
    return results


def format_table(results):
    has_f = "verified_rate" in results[0]
    head = "| Configuration | Recall@1 | Recall@3 | Recall@5 (95% CI) | MRR |"
    sep = "|---|---|---|---|---|"
    if has_f:
        head += " Verified | Claims supported |"
        sep += "---|---|"
    lines = [head, sep]
    for r in results:
        lo, hi = r["recall_at_5_ci95"]
        line = (f"| {r['label']} | {r['recall_at_1']:.2f} | {r['recall_at_3']:.2f} | "
                f"{r['recall_at_5']:.2f} ({lo:.2f}-{hi:.2f}) | {r['mrr']:.2f} |")
        if has_f:
            line += f" {r['verified_rate']:.2f} | {r['supported_claim_ratio']:.2f} |"
        lines.append(line)
    return "\n".join(lines)