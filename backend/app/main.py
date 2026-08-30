import json
import shutil
import uuid
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import config, db, ingestion, retrieval, pipeline

app = FastAPI(title="AskPDF - Multi-Document Research Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    db.init_db()
    if db.all_chunks():
        retrieval.build_index()


class QueryRequest(BaseModel):
    question: str
    doc_ids: list[str] | None = None


class GenerateCandidatesRequest(BaseModel):
    doc_ids: list[str] | None = None  # None = use every currently-loaded document


class CandidateQuestion(BaseModel):
    question: str
    doc_title: str
    expected_source_contains: str


class SaveCustomSetRequest(BaseModel):
    name: str
    questions: list[CandidateQuestion]


@app.get("/api/status")
def status():
    return {
        "llm_enabled": config.LLM_ENABLED,
        "documents_indexed": len(db.list_documents()),
        "retrieval_ready": retrieval.is_ready(),
    }


@app.get("/api/documents")
def list_documents():
    return db.list_documents()


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)):
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".pdf", ".txt", ".md"):
        raise HTTPException(400, "Only .pdf, .txt, and .md files are supported")

    dest_name = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    dest_path = config.UPLOADS_DIR / dest_name
    with dest_path.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    doc_id, title, chunk_rows = ingestion.ingest_document(dest_path, file.filename)
    if not chunk_rows:
        raise HTTPException(422, "No extractable text found in this file")

    db.insert_document(doc_id, file.filename, title, len(chunk_rows))
    db.insert_chunks(chunk_rows)
    retrieval.build_index()

    return {"id": doc_id, "title": title, "num_chunks": len(chunk_rows)}


@app.post("/api/documents/load-sample")
def load_sample_corpus():
    """Ingests the bundled sample corpus (three .txt files) so the app is
    demoable without the user needing their own PDFs on hand."""
    corpus_dir = Path(__file__).resolve().parent.parent / "eval" / "sample_corpus"
    existing_titles = {d["title"] for d in db.list_documents()}
    added = []
    for path in sorted(corpus_dir.glob("*.txt")):
        if path.stem in existing_titles:
            continue
        doc_id, title, chunk_rows = ingestion.ingest_document(path, path.name)
        db.insert_document(doc_id, path.name, title, len(chunk_rows))
        db.insert_chunks(chunk_rows)
        added.append(title)
    if added:
        retrieval.build_index()
    return {"added": added, "documents": db.list_documents()}


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str):
    db.delete_document(doc_id)
    retrieval.build_index()
    return {"deleted": doc_id}


@app.post("/api/query")
def query(req: QueryRequest):
    if not retrieval.is_ready():
        raise HTTPException(400, "Upload at least one document first")

    def event_stream():
        for event in pipeline.run(req.question, doc_filter_ids=req.doc_ids):
            event_type = event["stage"]
            yield f"event: {event_type}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/traces")
def traces():
    return db.recent_traces()


@app.get("/api/eval/qa-set")
def get_qa_set():
    path = Path(__file__).resolve().parent.parent / "eval" / "qa_set.json"
    if not path.exists():
        return []
    return json.loads(path.read_text())


@app.get("/api/eval/sets")
def eval_sets():
    """Both the built-in sample benchmark and any custom sets built from
    the user's own documents, each flagged with whether its required
    documents are currently loaded."""
    from . import eval_harness
    return eval_harness.list_eval_sets()


@app.post("/api/eval/generate-candidates")
def generate_eval_candidates(req: GenerateCandidatesRequest):
    """Drafts candidate questions from real chunks of the given documents
    (or every currently-loaded document, if none specified). These are
    NOT saved anywhere yet - the person reviews and edits them client-side,
    then explicitly saves via /api/eval/save-custom-set. See question_gen.py
    for how the evidence snippet is verified rather than trusted."""
    from . import question_gen
    doc_ids = req.doc_ids or [d["id"] for d in db.list_documents()]
    if not doc_ids:
        raise HTTPException(400, "No documents to generate questions from - upload something first")
    return question_gen.generate_candidates(doc_ids)


@app.post("/api/eval/save-custom-set")
def save_custom_eval_set(req: SaveCustomSetRequest):
    from . import eval_harness
    try:
        eval_set_id = eval_harness.save_custom_set(req.name, [q.dict() for q in req.questions])
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": eval_set_id}


@app.delete("/api/eval/sets/{eval_set_id}")
def delete_eval_set(eval_set_id: str):
    from . import eval_harness
    if eval_set_id == eval_harness.SAMPLE_SET_ID:
        raise HTTPException(400, "Can't delete the built-in sample benchmark")
    eval_harness.delete_custom_set(eval_set_id)
    return {"deleted": eval_set_id}


@app.post("/api/eval/run")
def run_eval(eval_set_id: str = "sample"):
    from . import eval_harness  # local import: only touched when eval is actually run
    return eval_harness.run_evaluation(eval_set_id=eval_set_id)


@app.get("/api/eval/results")
def eval_results(eval_set_id: str = "sample"):
    from . import eval_harness
    return eval_harness.latest_results(eval_set_id=eval_set_id)


@app.get("/api/eval/history")
def eval_history(eval_set_id: str = "sample"):
    """Every past run's summary for this eval set, oldest first - powers a
    trend view and regression detection instead of only ever seeing the
    single latest run."""
    from . import eval_harness
    return eval_harness.list_history(eval_set_id=eval_set_id)


# The frontend is a standalone Next.js app (see /frontend) that runs its own
# dev/prod server and talks to this API over HTTP - hence CORS above.