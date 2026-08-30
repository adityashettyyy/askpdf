import sqlite3
import json
import time
from contextlib import contextmanager
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    title TEXT NOT NULL,
    num_chunks INTEGER NOT NULL DEFAULT 0,
    uploaded_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    doc_title TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    page INTEGER,
    FOREIGN KEY(doc_id) REFERENCES documents(id)
);

CREATE TABLE IF NOT EXISTS query_traces (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    sub_queries TEXT NOT NULL,
    answer TEXT NOT NULL,
    verdict TEXT NOT NULL,
    sources TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    created_at REAL NOT NULL
);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def insert_document(doc_id, filename, title, num_chunks):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO documents (id, filename, title, num_chunks, uploaded_at) VALUES (?, ?, ?, ?, ?)",
            (doc_id, filename, title, num_chunks, time.time()),
        )


def insert_chunks(rows):
    """rows: list of (id, doc_id, doc_title, chunk_index, text, page)"""
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO chunks (id, doc_id, doc_title, chunk_index, text, page) VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )


def list_documents():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM documents ORDER BY uploaded_at DESC")]


def delete_document(doc_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))


def all_chunks():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM chunks")]


def chunks_by_ids(ids):
    if not ids:
        return []
    with get_conn() as conn:
        q = "SELECT * FROM chunks WHERE id IN ({})".format(",".join("?" * len(ids)))
        rows = {r["id"]: dict(r) for r in conn.execute(q, ids)}
    return [rows[i] for i in ids if i in rows]


def log_trace(trace_id, question, sub_queries, answer, verdict, sources, latency_ms):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO query_traces (id, question, sub_queries, answer, verdict, sources, latency_ms, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                trace_id,
                question,
                json.dumps(sub_queries),
                answer,
                verdict,
                json.dumps(sources),
                latency_ms,
                time.time(),
            ),
        )


def recent_traces(limit=20):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM query_traces ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["sub_queries"] = json.loads(d["sub_queries"])
        d["sources"] = json.loads(d["sources"])
        out.append(d)
    return out
