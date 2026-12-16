import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
# DATA_DIR is overridable so a container can mount a persistent volume.
DATA_DIR = Path(os.getenv("DATA_DIR") or (BASE_DIR / "data")).resolve()
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "askpdf.sqlite3"
EVAL_DIR = BASE_DIR / "eval"            # read-only bundled benchmark + sample corpus
EVAL_CUSTOM_DIR = DATA_DIR / "eval_custom"
EVAL_RESULTS_DIR = DATA_DIR / "eval_results"

for _d in (DATA_DIR, UPLOADS_DIR, EVAL_CUSTOM_DIR, EVAL_RESULTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
# Per-IP requests/minute on the expensive endpoints (query, upload, eval). 0 = off.
# Protects your LLM quota on a public deployment.
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))

# --- Per-visitor workspaces ---
# The browser sends a random X-Workspace-Id; each id sees only its own documents,
# history and eval sets. Requests with no id fall into the shared "public" workspace
# (fine locally / for scripts) unless REQUIRE_WORKSPACE_ID is set (do this when public).
REQUIRE_WORKSPACE_ID = os.getenv("REQUIRE_WORKSPACE_ID", "").strip().lower() in ("1", "true", "yes")
MAX_DOCS_PER_WORKSPACE = int(os.getenv("MAX_DOCS_PER_WORKSPACE", "10"))
# Workspaces idle this long are deleted automatically (0 = never).
WORKSPACE_TTL_DAYS = float(os.getenv("WORKSPACE_TTL_DAYS", "7"))
PUBLIC_WORKSPACE = "public"
# Comma-separated list of allowed browser origins, or "*" for any.
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]

CHUNK_TARGET_CHARS = 900          # target chunk size, before overlap
CHUNK_OVERLAP_CHARS = 150
HYBRID_TOP_K = 25                 # candidates pulled from BM25 / vector each
RERANK_KEEP_K = 5                 # survivors after reranking, sent to the LLM
RRF_K = 60                        # reciprocal rank fusion constant

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
# `or` rather than a getenv default: an empty `GROQ_MODEL=` line in .env
# (as in .env.example) is set-but-blank and would otherwise defeat the default.
LLM_MODEL = os.getenv("LLM_MODEL") or "claude-sonnet-4-6"
GROQ_MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-20b"
OPENAI_MODEL = os.getenv("OPENAI_MODEL") or "gpt-4o-mini"

GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT") or "low"

LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "4"))
LLM_BACKOFF_BASE_SECONDS = float(os.getenv("LLM_BACKOFF_BASE_SECONDS", "1.0"))

LLM_ENABLED = bool(ANTHROPIC_API_KEY or GROQ_API_KEY or OPENAI_API_KEY)