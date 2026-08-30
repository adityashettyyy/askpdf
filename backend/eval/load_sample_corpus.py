"""
Ingest the bundled sample corpus (three .txt files under eval/sample_corpus/)
straight into the local database, without going through the running server.
Useful for `python -m eval.run_eval` in a fresh clone, and for quickly
resetting to a known state.

    python -m eval.load_sample_corpus
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db, ingestion, retrieval  # noqa: E402

CORPUS_DIR = Path(__file__).resolve().parent / "sample_corpus"


def main():
    db.init_db()
    existing_titles = {d["title"] for d in db.list_documents()}

    for path in sorted(CORPUS_DIR.glob("*.txt")):
        title = path.stem
        if title in existing_titles:
            print(f"skip (already ingested): {title}")
            continue
        doc_id, title, chunk_rows = ingestion.ingest_document(path, path.name)
        db.insert_document(doc_id, path.name, title, len(chunk_rows))
        db.insert_chunks(chunk_rows)
        print(f"ingested: {title} ({len(chunk_rows)} chunks)")

    retrieval.build_index()
    print(f"\nIndex built. {len(db.list_documents())} documents ready.")


if __name__ == "__main__":
    main()
