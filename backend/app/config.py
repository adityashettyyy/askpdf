import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "askpdf.sqlite3"

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

CHUNK_TARGET_CHARS = 900          # target chunk size, before overlap
CHUNK_OVERLAP_CHARS = 150
HYBRID_TOP_K = 25                 # candidates pulled from BM25 / vector each
RERANK_KEEP_K = 5                 # survivors after reranking, sent to the LLM
RRF_K = 60                        # reciprocal rank fusion constant

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "claude-sonnet-4-6")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT", "low")

LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "4"))
LLM_BACKOFF_BASE_SECONDS = float(os.getenv("LLM_BACKOFF_BASE_SECONDS", "1.0"))

LLM_ENABLED = bool(ANTHROPIC_API_KEY or GROQ_API_KEY or OPENAI_API_KEY)
