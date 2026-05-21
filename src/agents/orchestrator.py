"""LangGraph StateGraph orchestrator: router node, Send fan-out, aggregator."""

import operator
from typing import Annotated, TypedDict

from langgraph.constants import Send
from langgraph.graph import END, START, StateGraph
from langsmith import traceable

from src.agents import logic, security, style
from src.models.schemas import AgentReviewResult, CodeReviewReport

# --- State -------------------------------------------------------------------

class State(TypedDict):
    """Shared state passed between all nodes in the review graph."""

    code: str
    language: str
    reviews: Annotated[list[AgentReviewResult], operator.add]
    report: CodeReviewReport | None


# --- Agent dispatch map ------------------------------------------------------

_AGENT_MAP = {
    "security": security.run,
    "style": style.run,
    "logic": logic.run,
}

# --- Nodes -------------------------------------------------------------------

def router(state: State) -> list[Send]:
    """Fan out to all three reviewer agents in parallel via Send.

    Returns three Send objects targeting the same 'reviewer' node, each
    carrying a different agent name in its payload. LangGraph runs all three
    concurrently and collects their outputs via the operator.add reducer on
    state.reviews.

    Args:
        state: Current graph state containing code and language.

    Returns:
        List of Send objects — one per reviewer agent.
    """
    return [
        Send("reviewer", {"code": state["code"], "language": state["language"], "agent": name})
        for name in _AGENT_MAP
    ]


def reviewer(payload: dict) -> dict:
    """Execute a single reviewer agent and return its result to state.reviews.

    Called three times in parallel by LangGraph, once per Send from router.
    Routes to the correct agent function via _AGENT_MAP.

    Args:
        payload: Dict with keys 'code', 'language', and 'agent' (agent name).

    Returns:
        Dict with 'reviews' key containing a single-item list, which
        operator.add merges into the shared state.reviews list.
    """
    agent_fn = _AGENT_MAP[payload["agent"]]
    result: AgentReviewResult = agent_fn(payload["code"], payload["language"])
    return {"reviews": [result]}


def aggregator(state: State) -> dict:
    """Merge all AgentReviewResults into a single CodeReviewReport.

    Flattens findings from all three agents, computes severity counts,
    builds a summary string, and returns the final report.

    Args:
        state: Graph state after all three reviewer nodes have completed.

    Returns:
        Dict with 'report' key containing the completed CodeReviewReport.
    """
    all_findings = [
        finding
        for review in state["reviews"]
        for finding in review.findings
    ]

    critical = sum(1 for f in all_findings if f.severity == "critical")
    warning = sum(1 for f in all_findings if f.severity == "warning")
    info = sum(1 for f in all_findings if f.severity == "info")
    total = len(all_findings)

    if total == 0:
        summary = "No issues found. The code looks clean across security, style, and logic checks."
    else:
        parts = []
        if critical:
            parts.append(f"{critical} critical")
        if warning:
            parts.append(f"{warning} warning")
        if info:
            parts.append(f"{info} info")
        summary = (
            f"Review complete. Found {total} issue(s): {', '.join(parts)} "
            f"across security, style, and logic checks."
        )

    return {
        "report": CodeReviewReport(
            summary=summary,
            total_findings=total,
            critical_count=critical,
            warning_count=warning,
            info_count=info,
            reviews=state["reviews"],
        )
    }


# --- Graph compilation -------------------------------------------------------

def _build_graph() -> StateGraph:
    """Construct and wire the LangGraph StateGraph."""
    graph = StateGraph(State)

    graph.add_node("router", router)
    graph.add_node("reviewer", reviewer)
    graph.add_node("aggregator", aggregator)

    graph.add_edge(START, "router")
    graph.add_conditional_edges("router", router)
    graph.add_edge("reviewer", "aggregator")
    graph.add_edge("aggregator", END)

    return graph


# Compiled once at import time — not per request.
_app = _build_graph().compile()


# --- Public entry point ------------------------------------------------------

@traceable(name="run_review", metadata={"pipeline": "code_review"})
def run_review(code: str, language: str) -> CodeReviewReport:
    """Run the full multi-agent code review pipeline.

    Invokes the compiled LangGraph with the submitted code, fans out to all
    three reviewer agents in parallel, aggregates their findings, and returns
    the final report.

    Args:
        code: Source code to review.
        language: Programming language of the code.

    Returns:
        CodeReviewReport containing all findings and summary counts.
    """
    final_state: State = _app.invoke(
        {
            "code": code,
            "language": language,
            "reviews": [],
            "report": None,
        }
    )
    return final_state["report"]
