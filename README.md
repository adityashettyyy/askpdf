# AskPDF – RAG Document Q&A Application

A full-stack **RAG (Retrieval-Augmented Generation)** application that allows users to upload documents and ask questions about their content. AskPDF retrieves relevant information from the uploaded documents and uses AI to generate grounded answers.

---

## Features

* RAG-based document question answering
* Upload and query PDF, Markdown, and text documents
* Hybrid retrieval using BM25 and TF-IDF/LSA
* Document chunking and relevant context retrieval
* Query reranking for improved results
* Multi-document question answering
* Source evidence for generated answers
* Answer faithfulness verification
* Custom evaluation sets and RAG evaluation
* Offline retrieval and evaluation support
* Streaming RAG pipeline traces

---

## Tech Stack

* **Frontend:** Next.js 14, React, Tailwind CSS
* **Backend:** Python, FastAPI
* **RAG:** BM25, TF-IDF, LSA, Reciprocal Rank Fusion
* **Database:** SQLite
* **Document Processing:** pypdf
* **AI:** OpenAI / Anthropic
* **Communication:** REST API, Server-Sent Events (SSE)

---

## How It Works

AskPDF follows a standard RAG pipeline:

```text
Documents
    ↓
Text Extraction
    ↓
Chunking
    ↓
Hybrid Retrieval
    ↓
Reranking
    ↓
Relevant Context
    ↓
AI Generation
    ↓
Verified Answer
```

The system first retrieves relevant information from the uploaded documents and then provides that context to the AI for answer generation.

---

## Getting Started

### Prerequisites

* **Python 3.10+**
* **Node.js 18+**
* **npm**

An LLM API key is optional. The application can also run in offline mode.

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
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a `.env` file inside the `backend` directory.

Example:

```env
OPENAI_API_KEY=your_api_key
```

An API key is optional when using offline mode.

### 4. Start the Backend

```powershell
uvicorn app.main:app --reload --port 8811
```

The backend will run on:

`http://localhost:8811`

### 5. Frontend Setup

Open a new terminal:

```powershell
cd frontend
npm install
npm run dev
```

The frontend will run on:

`http://localhost:3000`

---

## How to Use

1. Open `http://localhost:3000` in your browser.
2. Upload one or more documents.
3. Enter a question about the uploaded documents.
4. Ask AskPDF to retrieve relevant information.
5. Review the generated answer.
6. View the supporting document evidence.
7. Run evaluations using predefined or custom evaluation sets.

---

## Evaluation

AskPDF includes an evaluation system for testing the RAG pipeline.

The evaluation system supports:

* Retrieval evaluation
* Answer faithfulness evaluation
* Predefined evaluation datasets
* Custom evaluation sets
* Candidate question generation
* Evaluation history and results

This allows changes to the RAG pipeline to be tested using measurable results.

---

## Project Structure

```text
askpdf/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── pipeline.py
│   │   ├── ingestion.py
│   │   ├── retrieval.py
│   │   ├── reranker.py
│   │   ├── planner.py
│   │   ├── generation.py
│   │   ├── faithfulness.py
│   │   └── eval_harness.py
│   │
│   ├── data/
│   ├── eval/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── app/
│   ├── components/
│   ├── lib/
│   ├── public/
│   ├── package.json
│   └── next.config.js
│
├── .gitignore
├── package.json
└── README.md
```

---

## License

This project is open-source and available for learning and personal projects.
