"""Style reviewer agent (RAG: PEP 8 + Google Python Style Guide)."""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langsmith import traceable
from pydantic import BaseModel

from src.models.schemas import AgentReviewResult, Finding
from src.rag.retriever import retrieve

logger = logging.getLogger(__name__)

AGENT_NAME = "style"
COLLECTION_NAME = "python_style"
SYSTEM_PROMPT = """You are a Python style reviewer.
Your job is to identify style and formatting violations based strictly on the PEP 8
and Google Python Style Guide rules provided in context.

Rules:
- Only report violations that are directly supported by the retrieved guidelines.
- For each finding, cite the specific rule in the source field
  (e.g. "PEP 8 — Imports", "PEP 8 — Naming Conventions", "Google Style — Docstrings").
- Do not flag personal style preferences not covered by the provided context.
- Set severity to "warning" for clear rule violations and "info" for minor or
  optional improvements.
- Provide a concrete, actionable suggestion for every finding."""


class _ReviewOutput(BaseModel):
    """Structured output container for the LLM response."""

    findings: list[Finding]


def _build_prompt(code: str, language: str, chunks: list[dict]) -> str:
    """Assemble the user-turn prompt from code and retrieved context chunks.

    Args:
        code: Source code submitted for review.
        language: Programming language of the code.
        chunks: Retrieved RAG chunks, each with 'content', 'source', 'score'.

    Returns:
        Formatted prompt string to send as the human message.
    """
    context_sections = "\n\n".join(
        f"[Chunk {i + 1} — score: {c['score']}]\n{c['content']}"
        for i, c in enumerate(chunks)
    )
    return f"""You are reviewing the following {language} code:

```{language}
{code}
```

Relevant PEP 8 and Google Python Style Guide rules retrieved for this review:

{context_sections}

Based strictly on the style rules above, identify all style and formatting violations
in the code. If no violations are found, return an empty findings list."""


@traceable(name="style_agent", metadata={"agent": "style"})
def run(code: str, language: str) -> AgentReviewResult:
    """Run the style review agent on the submitted code.

    Retrieves relevant PEP 8 context, builds a prompt, calls gpt-4o-mini
    with structured output, and returns findings. Returns empty findings
    on any failure rather than propagating exceptions.

    Args:
        code: Source code to review.
        language: Programming language of the code.

    Returns:
        AgentReviewResult with agent_name, findings, and sources_consulted.
    """
    try:
        chunks = retrieve(query=code, collection_name=COLLECTION_NAME, k=3)
        sources_consulted = [c["source"] for c in chunks]

        user_prompt = _build_prompt(code, language, chunks)

        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
        structured_llm = llm.with_structured_output(_ReviewOutput)
        result: _ReviewOutput = structured_llm.invoke(
            [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )

        return AgentReviewResult(
            agent_name=AGENT_NAME,
            findings=result.findings,
            sources_consulted=sources_consulted,
        )

    except Exception:
        logger.exception("Style agent failed — returning empty findings")
        return AgentReviewResult(
            agent_name=AGENT_NAME,
            findings=[],
            sources_consulted=[],
        )
