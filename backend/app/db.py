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
    uploaded_at REAL NOT NULL,
    owner TEXT NOT NULL DEFAULT 'public'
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
    created_at REAL NOT NULL,
    owner TEXT NOT NULL DEFAULT 'public'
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


def _add_column_if_missing(conn, table, column, ddl):
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # Migrate databases created before workspaces existed: their rows become "public".
        _add_column_if_missing(conn, "documents", "owner", "TEXT NOT NULL DEFAULT 'public'")
        _add_column_if_missing(conn, "query_traces", "owner", "TEXT NOT NULL DEFAULT 'public'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_owner ON query_traces(owner, created_at)")


def insert_document(doc_id, filename, title, num_chunks, owner="public"):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO documents (id, filename, title, num_chunks, uploaded_at, owner) VALUES (?, ?, ?, ?, ?, ?)",
            (doc_id, filename, title, num_chunks, time.time(), owner),
        )


def insert_chunks(rows):
    """rows: list of (id, doc_id, doc_title, chunk_index, text, page)"""
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO chunks (id, doc_id, doc_title, chunk_index, text, page) VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )


def list_documents(owner=None):
    """owner=None returns every workspace's documents (internal use only)."""
    with get_conn() as conn:
        if owner is None:
            rows = conn.execute("SELECT * FROM documents ORDER BY uploaded_at DESC")
        else:
            rows = conn.execute("SELECT * FROM documents WHERE owner = ? ORDER BY uploaded_at DESC", (owner,))
        return [dict(r) for r in rows]


def delete_document(doc_id, owner=None):
    """Deletes only if the document belongs to `owner` (None = skip the check). Returns True if deleted."""
    with get_conn() as conn:
        if owner is not None:
            row = conn.execute("SELECT 1 FROM documents WHERE id = ? AND owner = ?", (doc_id, owner)).fetchone()
            if not row:
                return False
        conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
        cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        return cur.rowcount > 0


def delete_owner_data(owner):
    """Removes every document, chunk and trace belonging to a workspace."""
    with get_conn() as conn:
        conn.execute("DELETE FROM chunks WHERE doc_id IN (SELECT id FROM documents WHERE owner = ?)", (owner,))
        n = conn.execute("DELETE FROM documents WHERE owner = ?", (owner,)).rowcount
        conn.execute("DELETE FROM query_traces WHERE owner = ?", (owner,))
        return n


def stale_owners(cutoff_ts):
    """Workspaces (other than the shared public one) whose latest activity is older than cutoff_ts."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT owner, MAX(ts) AS last_active FROM (
                SELECT owner, uploaded_at AS ts FROM documents
                UNION ALL
                SELECT owner, created_at AS ts FROM query_traces
            ) WHERE owner != 'public' GROUP BY owner
            """
        ).fetchall()
    return [r["owner"] for r in rows if r["last_active"] < cutoff_ts]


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


def log_trace(trace_id, question, sub_queries, answer, verdict, sources, latency_ms, owner="public"):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO query_traces (id, question, sub_queries, answer, verdict, sources, latency_ms, created_at, owner) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                trace_id,
                question,
                json.dumps(sub_queries),
                answer,
                verdict,
                json.dumps(sources),
                latency_ms,
                time.time(),
                owner,
            ),
        )


def recent_traces(limit=20, owner="public"):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM query_traces WHERE owner = ? ORDER BY created_at DESC LIMIT ?", (owner, limit)
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["sub_queries"] = json.loads(d["sub_queries"])
        d["sources"] = json.loads(d["sources"])
        out.append(d)
    return out