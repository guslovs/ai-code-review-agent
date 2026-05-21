"""Logic reviewer agent (RAG: common Python bug patterns)."""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langsmith import traceable
from pydantic import BaseModel

from src.models.schemas import AgentReviewResult, Finding
from src.rag.retriever import retrieve

logger = logging.getLogger(__name__)

AGENT_NAME = "logic"
COLLECTION_NAME = "bug_patterns"
SYSTEM_PROMPT = """You are a Python logic reviewer.
Your job is to identify bugs, anti-patterns, and logic errors based strictly on the
common Python bug patterns provided in context.

Rules:
- Only report issues that are directly supported by the retrieved bug patterns.
- For each finding, cite the specific pattern in the source field
  (e.g. "Mutable Default Arguments", "Late-Binding Closures", "Bare except Clause").
- Do not flag speculative issues not covered by the provided context.
- Set severity to "critical" for bugs that cause incorrect behaviour or data loss,
  "warning" for anti-patterns likely to cause bugs, and "info" for code smell
  with low immediate risk.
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

Relevant common Python bug patterns retrieved for this review:

{context_sections}

Based strictly on the bug patterns above, identify all logic errors and anti-patterns
in the code. If no issues are found, return an empty findings list."""


@traceable(name="logic_agent", metadata={"agent": "logic"})
def run(code: str, language: str) -> AgentReviewResult:
    """Run the logic review agent on the submitted code.

    Retrieves relevant bug pattern context, builds a prompt, calls gpt-4o-mini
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
        logger.exception("Logic agent failed — returning empty findings")
        return AgentReviewResult(
            agent_name=AGENT_NAME,
            findings=[],
            sources_consulted=[],
        )
