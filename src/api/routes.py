"""API route definitions: POST /review, GET /health."""

import logging

from fastapi import APIRouter, HTTPException
from langsmith import traceable

from src.agents.orchestrator import run_review
from src.models.schemas import CodeReviewReport, ReviewRequest

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/review", response_model=CodeReviewReport)
@traceable(name="POST /review", metadata={"layer": "api"})
def review(request: ReviewRequest) -> CodeReviewReport:
    """Run a multi-agent code review on the submitted code.

    Fans out to security, style, and logic reviewer agents in parallel,
    aggregates their findings, and returns the full report.

    Args:
        request: ReviewRequest body with 'code' and optional 'language'.

    Returns:
        CodeReviewReport containing all findings, severity counts, and summary.

    Raises:
        HTTPException: 500 if the review pipeline fails.
    """
    try:
        report = run_review(code=request.code, language=request.language)
        return report
    except Exception:
        logger.exception("Review pipeline failed")
        raise HTTPException(
            status_code=500,
            detail="Review pipeline failed. Please try again.",
        )


@router.get("/health")
def health() -> dict:
    """Health check endpoint for load balancers and container probes.

    Returns:
        Dict with 'status' key set to 'ok'.
    """
    return {"status": "ok"}
