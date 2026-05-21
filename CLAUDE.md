# AI Code Review Agent

Multi-agent AI code review system that analyzes Python code for security vulnerabilities, style violations, and logic errors — grounded in real standards via RAG retrieval, with full LangSmith observability and an automated evaluation suite.

## Tech Stack

- Python 3.11+
- FastAPI (backend API)
- LangGraph (multi-agent orchestration)
- LangChain + OpenAI (LLM calls, gpt-4o-mini for agents)
- LangSmith (tracing and observability — every node traced)
- ChromaDB (vector store, one collection per agent)
- OpenAI embeddings (text-embedding-3-small)
- DeepEval (evaluation framework)
- Pydantic v2 (all structured data)
- Docker (containerization)
- Render (deployment)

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
│ RAG: OWASP  │   │ RAG: PEP8 + │   │ RAG: Common  │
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

## Project Structure

```
ai-code-review-agent/
├── CLAUDE.md
├── README.md
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example            # Template for env vars (never commit .env)
├── src/
│   ├── __init__.py
│   ├── main.py             # FastAPI app entry point
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py       # POST /review, GET /health
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── orchestrator.py # LangGraph StateGraph, Send fan-out, aggregator
│   │   ├── security.py     # Security reviewer agent
│   │   ├── style.py        # Style reviewer agent
│   │   └── logic.py        # Logic reviewer agent
│   ├── rag/
│   │   ├── __init__.py
│   │   ├── ingest.py       # Chunking + embedding pipeline for all knowledge bases
│   │   ├── retriever.py    # Query interface per collection
│   │   └── knowledge/      # Raw text files to embed
│   │       ├── owasp_top_10.md
│   │       ├── pep8_guide.md
│   │       └── common_bugs.md
│   └── models/
│       ├── __init__.py
│       └── schemas.py      # All Pydantic models (ReviewRequest, Finding, CodeReviewReport)
├── eval/
│   ├── __init__.py
│   ├── run_evals.py        # Main eval runner script
│   ├── test_cases.json     # 30 test cases: code snippets + expected findings
│   └── results/            # Eval output scores (gitignored)
└── tests/
    ├── __init__.py
    ├── test_agents.py
    ├── test_rag.py
    └── test_api.py
```

## Pydantic Models (src/models/schemas.py)

Define these models — every agent returns structured data, no free-form strings:

```python
class ReviewRequest(BaseModel):
    code: str
    language: str = "python"

class Finding(BaseModel):
    category: Literal["security", "style", "logic"]
    severity: Literal["critical", "warning", "info"]
    line_number: int | None = None
    issue: str                    # What's wrong
    suggestion: str               # How to fix it
    source: str                   # Which standard/guideline (from RAG)

class AgentReviewResult(BaseModel):
    agent_name: str
    findings: list[Finding]
    sources_consulted: list[str]  # RAG sources used

class CodeReviewReport(BaseModel):
    summary: str
    total_findings: int
    critical_count: int
    warning_count: int
    info_count: int
    reviews: list[AgentReviewResult]
```

## LangGraph Orchestrator (src/agents/orchestrator.py)

- State class holds: code, language, list of AgentReviewResult, final CodeReviewReport
- Router node fans out to all three agents using Send (parallel execution)
- Each agent node: receives code → queries its ChromaDB collection → calls LLM with code + retrieved context → returns AgentReviewResult
- Aggregator node: collects all AgentReviewResult entries → builds final CodeReviewReport
- Graph: router → [security, style, logic] → aggregator

## RAG Knowledge Bases (src/rag/)

Three separate ChromaDB collections:

1. `owasp_security` — OWASP Top 10 2021 content (SQL injection, XSS, broken auth, etc.)
2. `python_style` — PEP 8 + Google Python Style Guide excerpts
3. `bug_patterns` — Common Python bug patterns (off-by-one, None handling, type coercion, exception swallowing)

Chunking strategy: 500 tokens per chunk, 50 token overlap. Use RecursiveCharacterTextSplitter.
Embedding model: text-embedding-3-small.
Each agent queries ONLY its own collection — never cross-query.

## LangSmith Tracing

- Set env vars: LANGCHAIN_TRACING_V2=true, LANGCHAIN_API_KEY, LANGCHAIN_PROJECT="ai-code-review-agent"
- Every LangGraph node is automatically traced
- Add @traceable decorator to the RAG retrieval functions
- Add metadata tags to each agent run: {"agent": "security"}, {"agent": "style"}, {"agent": "logic"}

## Eval Suite (eval/)

Use DeepEval framework. Test dimensions:

1. **Answer Relevance** — Does the review actually address issues in the code?
2. **Faithfulness** — Are the cited standards actually from the retrieved documents?
3. **Hallucination** — Does the agent invent standards or guidelines that don't exist?

Test cases format (eval/test_cases.json):
```json
[
  {
    "id": "sec_001",
    "code": "query = f\"SELECT * FROM users WHERE id = {user_input}\"",
    "expected_category": "security",
    "expected_severity": "critical",
    "expected_keywords": ["SQL injection", "parameterized"]
  }
]
```

Target: 30 test cases (10 per agent category). Log scores to eval/results/.

## Environment Variables (.env.example)

```
OPENAI_API_KEY=
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=
LANGCHAIN_PROJECT=ai-code-review-agent
CHROMA_PERSIST_DIRECTORY=./chroma_db
```

## Common Commands

- Dev server: `uvicorn src.main:app --reload --port 8000`
- Run tests: `pytest tests/ -v`
- Run evals: `python -m eval.run_evals`
- Ingest knowledge bases: `python -m src.rag.ingest`
- Docker build: `docker build -t code-review-agent .`
- Docker run: `docker run -p 8000:8000 --env-file .env code-review-agent`

## Rules

- All imports use absolute paths from project root (src.agents.security, etc.)
- Every function has type hints and a docstring
- Pydantic models for ALL data flowing between components — no raw dicts
- Never hardcode API keys — always from environment variables
- Agent prompts go in the agent files as module-level constants, not inline strings
- Error handling: every agent must handle LLM failures gracefully and return an empty findings list rather than crashing the whole pipeline
- RAG retrieval: always return top 3 chunks, include similarity scores
- Git: commit after each working phase, meaningful commit messages
