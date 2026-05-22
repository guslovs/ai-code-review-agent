# AI Code Review Agent

A multi-agent system that reviews Python code for security vulnerabilities, style violations, and logic errors. Each review is grounded in real standards via RAG retrieval — OWASP Top 10, PEP 8, and common Python bug patterns — with full LangSmith observability and an automated DeepEval evaluation suite.

---

## Architecture

```
POST /review (code: str, language: str)
        │
        ▼
┌─────────────────┐
│   Orchestrator   │  ← LangGraph StateGraph
│   (router node)  │
└────────┬────────┘
         │ Fan-out via Send (parallel)
         ├──────────────────┬──────────────────┐
         ▼                  ▼                  ▼
┌─────────────┐   ┌──────────────┐   ┌──────────────┐
│  Security   │   │    Style     │   │    Logic     │
│  Reviewer   │   │   Reviewer   │   │   Reviewer   │
│             │   │              │   │              │
│ RAG: OWASP  │   │ RAG: PEP 8 + │   │ RAG: Common  │
│ Top 10      │   │ Google Style │   │ Bug Patterns │
└──────┬──────┘   └──────┬───────┘   └──────┬───────┘
       │                 │                   │
       └────────────┬────┘───────────────────┘
                    ▼
          ┌─────────────────┐
          │   Aggregator    │  ← Merges all findings
          │   (terminal)    │
          └────────┬────────┘
                   ▼
          CodeReviewReport (Pydantic)
```

---

## Tech Stack

- **Python 3.11+**
- **FastAPI** — REST API
- **LangGraph** — multi-agent orchestration with parallel fan-out
- **LangChain + OpenAI** — LLM calls via `gpt-4o-mini`
- **LangSmith** — tracing and observability on every node
- **ChromaDB** — vector store, one collection per agent
- **OpenAI embeddings** — `text-embedding-3-small`
- **DeepEval** — evaluation framework (relevancy, faithfulness, hallucination)
- **Pydantic v2** — structured data for all agent I/O
- **Docker** — containerisation
- **Render** — deployment

---

## Project Structure

```
ai-code-review-agent/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── src/
│   ├── main.py                     # FastAPI entry point
│   ├── api/
│   │   └── routes.py               # POST /review, GET /health
│   ├── agents/
│   │   ├── orchestrator.py         # LangGraph StateGraph
│   │   ├── security.py             # Security reviewer (OWASP RAG)
│   │   ├── style.py                # Style reviewer (PEP 8 RAG)
│   │   └── logic.py                # Logic reviewer (bug patterns RAG)
│   ├── rag/
│   │   ├── ingest.py               # Chunk + embed + store pipeline
│   │   ├── retriever.py            # ChromaDB query interface
│   │   └── knowledge/
│   │       ├── owasp_top_10.md
│   │       ├── pep8_guide.md
│   │       └── common_bugs.md
│   └── models/
│       └── schemas.py              # Pydantic models
├── eval/
│   ├── run_evals.py                # DeepEval runner
│   ├── test_cases.json             # 30 test cases
│   └── results/                    # Eval output (gitignored)
└── tests/
    ├── test_agents.py
    ├── test_rag.py
    └── test_api.py
```

---

## Local Setup

### Prerequisites

- Python 3.11+
- An OpenAI API key
- A LangSmith API key (free at [smith.langchain.com](https://smith.langchain.com))

### Install

```bash
git clone https://github.com/your-username/ai-code-review-agent
cd ai-code-review-agent

python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
```

### Configure environment

```bash
cp .env.example .env
```

Open `.env` and fill in:

```
OPENAI_API_KEY=sk-...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=ls__...
LANGCHAIN_PROJECT=ai-code-review-agent
CHROMA_PERSIST_DIRECTORY=./chroma_db
```

### Ingest knowledge bases

This embeds the three knowledge files into ChromaDB. Run once before starting the server:

```bash
python -m src.rag.ingest
```

Expected output:
```
Persisting ChromaDB to: ./chroma_db

[owasp_security] Loading owasp_top_10.md ... 12 chunks ingested.
[python_style] Loading pep8_guide.md ... 11 chunks ingested.
[bug_patterns] Loading common_bugs.md ... 13 chunks ingested.

Ingestion complete.
```

### Start the server

```bash
uvicorn src.main:app --reload --port 8000
```

API docs available at [http://localhost:8000/docs](http://localhost:8000/docs).

---

## Docker Setup

### Build

The ingestion step runs during the build so ChromaDB data is baked into the image:

```bash
docker build --build-arg OPENAI_API_KEY=sk-... -t code-review-agent .
```

### Run

```bash
docker run -p 8000:8000 --env-file .env code-review-agent
```

### docker-compose

```bash
docker-compose up --build
```

Requires `OPENAI_API_KEY` to be set in `.env` — it is passed as a build arg automatically.

---

## API Usage

### `POST /review`

```bash
curl -X POST http://localhost:8000/review \
  -H "Content-Type: application/json" \
  -d '{
    "code": "def get_user(uid):\n    q = f\"SELECT * FROM users WHERE id = {uid}\"\n    return db.execute(q).fetchone()",
    "language": "python"
  }'
```

Example response:

```json
{
  "summary": "Review complete. Found 1 issue(s): 1 critical across security, style, and logic checks.",
  "total_findings": 1,
  "critical_count": 1,
  "warning_count": 0,
  "info_count": 0,
  "reviews": [
    {
      "agent_name": "security",
      "findings": [
        {
          "category": "security",
          "severity": "critical",
          "line_number": 2,
          "issue": "SQL query is constructed using an f-string with user-supplied input, making it vulnerable to SQL injection.",
          "suggestion": "Use parameterised queries: db.execute('SELECT * FROM users WHERE id = %s', (uid,))",
          "source": "OWASP A03: Injection"
        }
      ],
      "sources_consulted": ["owasp_security"]
    },
    {
      "agent_name": "style",
      "findings": [],
      "sources_consulted": ["python_style"]
    },
    {
      "agent_name": "logic",
      "findings": [],
      "sources_consulted": ["bug_patterns"]
    }
  ]
}
```

### `GET /health`

```bash
curl http://localhost:8000/health
# {"status": "ok"}
```

---

## Running Evaluations

Requires the server dependencies and a populated ChromaDB (run ingest first):

```bash
python -m eval.run_evals
```

Runs 30 test cases through the full pipeline and scores each with DeepEval metrics. Takes approximately 5–10 minutes. Results are saved to `eval/results/eval_<timestamp>.json`.

---

## Eval Results

| Category | Pass Rate | Avg Relevancy | Avg Faithfulness | Avg Hallucination |
|----------|-----------|---------------|------------------|-------------------|
| security | 90% | 0.79 | 0.92 | 0.43 |
| style | 60% | 0.53 | 0.87 | 0.57 |
| logic | 100% | 1.00 | 1.00 | 0.70 |
| **OVERALL** | **83%** | **0.77** | **0.93** | **0.57** |

*Pass = ≥3 of 5 conditions met (keyword match, severity match, relevancy≥0.7, faithfulness≥0.7, hallucination≤0.3). 30 test cases across security, style, and logic categories.*

---

## LangSmith Tracing

Every request is fully traced. Set `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY` in `.env`, then view traces at [smith.langchain.com](https://smith.langchain.com) under the project `ai-code-review-agent`.

Each trace shows the full pipeline hierarchy:

```
POST /review
└── run_review
    ├── LangGraph: router
    ├── LangGraph: reviewer × 3 (parallel)
    │   ├── security_agent → retrieve → ChatOpenAI
    │   ├── style_agent    → retrieve → ChatOpenAI
    │   └── logic_agent    → retrieve → ChatOpenAI
    └── LangGraph: aggregator
```

---

## Deployment on Render

1. Push the repo to GitHub
2. Create a new **Web Service** on Render, select **Docker** runtime
3. Set environment variables in the Render dashboard (all keys from `.env.example`)
4. Set the health check path to `/health`
5. Deploy — Render builds the image (ingestion runs during build) and starts the container
