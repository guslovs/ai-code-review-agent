"""Pydantic v2 models: ReviewRequest, Finding, AgentReviewResult, CodeReviewReport."""

from typing import Literal

from pydantic import BaseModel, Field


class ReviewRequest(BaseModel):
    """Incoming request payload for a code review."""

    code: str = Field(..., description="Source code to review.")
    language: str = Field("python", description="Programming language of the code.")


class Finding(BaseModel):
    """A single issue identified by a reviewer agent."""

    category: Literal["security", "style", "logic"] = Field(
        ..., description="Which reviewer category produced this finding."
    )
    severity: Literal["critical", "warning", "info"] = Field(
        ..., description="Severity level of the issue."
    )
    line_number: int | None = Field(
        None, description="Line number where the issue occurs, if determinable."
    )
    issue: str = Field(..., description="Description of what is wrong.")
    suggestion: str = Field(..., description="Concrete recommendation to fix the issue.")
    source: str = Field(
        ..., description="Standard or guideline the finding is grounded in (from RAG)."
    )


class AgentReviewResult(BaseModel):
    """Output produced by one reviewer agent."""

    agent_name: str = Field(..., description="Identifier of the agent (e.g. 'security').")
    findings: list[Finding] = Field(
        default_factory=list, description="All findings from this agent."
    )
    sources_consulted: list[str] = Field(
        default_factory=list, description="RAG document chunks referenced during review."
    )


class CodeReviewReport(BaseModel):
    """Final aggregated report returned by the /review endpoint."""

    summary: str = Field(..., description="High-level narrative of the review.")
    total_findings: int = Field(..., description="Total number of findings across all agents.")
    critical_count: int = Field(..., description="Number of critical-severity findings.")
    warning_count: int = Field(..., description="Number of warning-severity findings.")
    info_count: int = Field(..., description="Number of info-severity findings.")
    reviews: list[AgentReviewResult] = Field(
        ..., description="Per-agent results that make up this report."
    )
