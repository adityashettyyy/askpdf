import os
import sys
import tempfile
from pathlib import Path

# Must be set before `app.config` is imported so tests never touch real data.
_TMP = tempfile.mkdtemp(prefix="askpdf-test-")
os.environ["DATA_DIR"] = _TMP
for key in ("ANTHROPIC_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY"):
    os.environ[key] = ""
os.environ["MAX_UPLOAD_MB"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, retrieval  # noqa: E402
from app import main as main_module  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    """Fresh DB + index for every test, offline mode (no LLM keys)."""
    if config.DB_PATH.exists():
        config.DB_PATH.unlink()
    main_module._hits.clear()
    with TestClient(app) as c:
        retrieval.build_index()
        yield c


@pytest.fixture()
def loaded(client):
    r = client.post("/api/documents/load-sample")
    assert r.status_code == 200
    return client