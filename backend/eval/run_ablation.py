"""Compare retrieval configurations on the bundled 40-question benchmark.

    python -m eval.run_ablation                 # retrieval metrics only (no LLM, deterministic)
    python -m eval.run_ablation --faithfulness  # also generate + judge answers per config
                                                # (uses your LLM key if one is set)
    python -m eval.run_ablation --corpus DIR --qa FILE   # your own documents / questions

Runs in a throwaway data directory, so it never touches your uploaded documents.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

# Must happen before `app` is imported: isolate all state in a temp dir.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="askpdf-ablation-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import ablation, db, ingestion, retrieval  # noqa: E402

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=HERE / "benchmark_corpus")
    ap.add_argument("--qa", type=Path, default=HERE / "benchmark_qa.json")
    ap.add_argument("--chunk-chars", type=int, default=None,
                    help="chunk size in characters (default: app setting, 900). Smaller = more, finer chunks = a harder test.")
    ap.add_argument("--faithfulness", action="store_true")
    ap.add_argument("--json", type=Path, help="also write results to this file")
    args = ap.parse_args()

    db.init_db()
    for path in sorted(args.corpus.glob("*")):
        if path.suffix.lower() not in (".txt", ".md", ".pdf"):
            continue
        doc_id, title, rows = ingestion.ingest_document(path, path.name, chunk_chars=args.chunk_chars)
        db.insert_document(doc_id, path.name, title, len(rows))
        db.insert_chunks(rows)
    retrieval.build_index()

    questions = json.loads(args.qa.read_text())
    n_chunks = len(db.all_chunks())
    print(f"Corpus: {len(db.list_documents())} documents, {n_chunks} chunks | {len(questions)} labelled questions\n")

    results = ablation.run(questions, with_faithfulness=args.faithfulness)
    print(ablation.format_table(results))
    if args.faithfulness:
        print(f"\nFaithfulness method: {results[0]['faithfulness_method']}")
    if args.json:
        args.json.write_text(json.dumps({"chunks": n_chunks, "questions": len(questions), "results": results}, indent=2))


if __name__ == "__main__":
    main()