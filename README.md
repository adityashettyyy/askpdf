# AskPDF – RAG Document Q&A Application

A full-stack **RAG (Retrieval-Augmented Generation)** application that lets users upload documents and ask questions about their content. AskPDF retrieves the relevant passages and uses an LLM to generate grounded, source-cited answers, then checks each claim against the evidence.

---

## Features

* RAG-based document question answering with source evidence (document, chunk, page)
* Upload and query PDF, Markdown, and text documents
* Hybrid retrieval: BM25 + TF-IDF/LSA vectors fused with Reciprocal Rank Fusion
* Sentence-aware chunking so PDF pages split into focused chunks
* Query reranking for improved results
* Multi-document questions: comparison questions are split per document and routed only to the relevant documents
* Document scoping: restrict a question to selected documents
* Answer faithfulness verification, checked claim by claim
* Evaluation ledger: Recall@5, MRR, verified rate, latency, history and regression detection
* Custom evaluation sets generated from your own documents
* Retrieval ablation benchmark (BM25 vs vector vs hybrid vs hybrid + rerank)
* Offline mode (no API key needed) for retrieval and evaluation
* Streaming RAG pipeline trace (SSE)
* Private workspace per visitor: uploads, history and evals are never shown to other visitors
* Per-IP rate limiting, upload quotas and automatic cleanup of old workspaces

---

## Tech Stack

* **Frontend:** Next.js 14, React (JavaScript), Tailwind CSS
* **Backend:** Python, FastAPI
* **RAG:** BM25, TF-IDF, LSA, Reciprocal Rank Fusion
* **Database:** SQLite
* **Document Processing:** pypdf
* **AI:** Anthropic / Groq / OpenAI (optional)
* **Communication:** REST API, Server-Sent Events (SSE)
* **Deployment:** Docker, Render blueprint, GitHub Actions CI

---

## How It Works

```text
Documents
    ↓
Text Extraction
    ↓
Chunking
    ↓
Planning (single lookup or per-document sub-questions)
    ↓
Hybrid Retrieval
    ↓
Reranking
    ↓
Relevant Context
    ↓
AI Generation
    ↓
Claim-by-claim Verification
    ↓
Verified Answer
```

For comparison questions that do not name documents, the planner first runs one search across all documents and keeps only those that score well, so unrelated documents do not clutter the answer.

---

## Getting Started

### Prerequisites

* **Python 3.11 or 3.12** (pinned dependencies may not install on 3.13)
* **Node.js 18+**
* **npm**

An LLM API key is optional. Without one the application runs in offline mode (retrieval works, answers show the top passages).

### 1. Clone the Repository

```bash
git clone https://github.com/adityashettyyy/askpdf.git
cd askpdf
```

### 2. Backend Setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

`requirements-dev.txt` includes `requirements.txt` plus the test tools. Use `requirements.txt` alone for production.

### 3. Configure Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in what you need.

```env
GROQ_API_KEY=your_api_key
# or ANTHROPIC_API_KEY / OPENAI_API_KEY
```

Leave the keys empty to use offline mode. Never commit `.env`.

### 4. Start the Backend

```powershell
uvicorn app.main:app --reload --port 8811
```

The backend will run on `http://localhost:8811`.

### 5. Frontend Setup

Open a new terminal:

```powershell
cd frontend
npm install
npm run dev
```

The frontend will run on `http://localhost:3000`. See `frontend/.env.example` if your backend is on a different address.

---

## How to Use

1. Open `http://localhost:3000` in your browser.
2. Upload one or more documents (or load the sample documents).
3. Optionally select which documents a question should search.
4. Enter a question, for example *"Compare the resignation notice for employees with the customer termination notice"*.
5. Review the answer, its verification verdict and the pipeline trace.
6. Open the evidence cards to read the supporting passages.
7. Open the Eval Ledger to run evaluations or generate a custom eval set.

Four linked sample PDFs are in `samples/` (36 chunks) for trying multi-document questions.

---

## Evaluation

AskPDF includes an evaluation system for testing the RAG pipeline:

* Retrieval metrics: Recall@5, MRR and the rank of the first correct passage
* Answer faithfulness (LLM judge, or a lexical heuristic offline)
* Predefined and custom evaluation sets, with candidate question generation
* Run history with regression detection, and report export

### Retrieval ablation

A reproducible 40-question benchmark over a 6-document corpus runs offline:

```bash
cd backend
python -m eval.run_ablation
```

Default chunking (900 characters, 26 chunks):

| Configuration | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| BM25 only | 0.55 | 0.80 | 0.93 | 0.70 |
| LSA vector only | 0.57 | 0.90 | 0.93 | 0.73 |
| Hybrid (BM25 + LSA, RRF) | 0.57 | 0.88 | 0.93 | 0.73 |
| Hybrid + rerank | 0.62 | 0.90 | 0.93 | 0.76 |

The benchmark documents and questions are synthetic and written by the same author. With 40 questions the confidence intervals overlap, so the gains from fusion and reranking are directional, not statistically significant. `python -m eval.run_ablation --faithfulness` measures faithfulness per configuration when an LLM key is configured.

---

## Testing

```powershell
cd backend
pytest -q
```

54 tests covering chunking, routing, retrieval, reranking, claim verification, the evaluation harness, workspace isolation and full API round-trips.

---

## Deployment

* **Docker:** `backend/Dockerfile` and `frontend/Dockerfile` build production images.
* **Render:** `render.yaml` defines the backend and frontend services.
* **CI:** GitHub Actions runs the tests, the retrieval gate and the builds.

For a public deployment, set `REQUIRE_WORKSPACE_ID=true` so every visitor gets a private workspace. Rate limiting uses in-memory counters, so run a single backend worker.

---

## Project Structure

```text
askpdf/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── pipeline.py
│   │   ├── planner.py
│   │   ├── ingestion.py
│   │   ├── retrieval.py
│   │   ├── reranker.py
│   │   ├── generation.py
│   │   ├── faithfulness.py
│   │   ├── eval_harness.py
│   │   ├── question_gen.py
│   │   └── ablation.py
│   │
│   ├── eval/            # benchmark corpus, QA set, run_eval.py, run_ablation.py
│   ├── tests/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── .env.example
│
├── frontend/
│   ├── app/
│   ├── components/
│   ├── lib/
│   ├── public/
│   ├── Dockerfile
│   └── next.config.js
│
├── samples/             # linked sample PDFs for multi-document questions
├── .github/workflows/
├── render.yaml
├── .gitignore
└── README.md
```

---

## License

See the `LICENSE` file.
