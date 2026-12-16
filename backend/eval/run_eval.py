"""
Standalone CLI for the eval harness - run from backend/ with:

    python -m eval.run_eval

Prints a summary table and writes the full report to <DATA_DIR>/eval_results/report_sample.json.
Requires the sample corpus (or your own documents) to already be ingested -
see eval/load_sample_corpus.py to ingest the bundled sample corpus into a
fresh local database without going through the HTTP API.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db, retrieval, eval_harness  # noqa: E402


def main():
    db.init_db()
    retrieval.build_index()
    report = eval_harness.run_evaluation()

    if "error" in report:
        print(f"Eval run failed: {report['error']}")
        sys.exit(1)

    s = report["summary"]
    print("\n=== AskPDF Eval Report ===")
    print(f"Questions evaluated:            {s['num_questions']}")
    print(f"LLM enabled:                     {s['llm_enabled']}")
    print(f"Retrieval recall@5 (pre-rerank):     {s['retrieval_precision_at_5_before_rerank']*100:.1f}%")
    print(f"Retrieval recall@5 (post-rerank):    {s['retrieval_precision_at_5_after_rerank']*100:.1f}%")
    print(f"Faithfulness - verified rate:    {s['verified_rate']*100:.1f}%")
    print(f"Faithfulness - unsupported rate: {s['unsupported_rate']*100:.1f}%")
    print(f"Avg end-to-end latency:          {s['avg_latency_ms']:.0f} ms")
    print(f"Faithfulness check method:       {s['faithfulness_method']}")
    print(f"\nFull report written to {eval_harness.RESULTS_DIR / 'report_sample.json'}\n")


if __name__ == "__main__":
    main()