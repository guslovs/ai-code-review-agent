"""DeepEval evaluation runner: answer relevancy, faithfulness, hallucination."""

import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from deepeval import evaluate
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, HallucinationMetric
from deepeval.test_case import LLMTestCase

from src.agents.orchestrator import run_review
from src.models.schemas import CodeReviewReport

logger = logging.getLogger(__name__)

TEST_CASES_PATH = Path(__file__).parent / "test_cases.json"
RESULTS_DIR = Path(__file__).parent / "results"

RELEVANCY_THRESHOLD = 0.7
FAITHFULNESS_THRESHOLD = 0.7
HALLUCINATION_THRESHOLD = 0.3  # lower is better — threshold is max allowed


# --- Loading -----------------------------------------------------------------

def load_test_cases(path: Path = TEST_CASES_PATH) -> list[dict]:
    """Load test cases from JSON file.

    Args:
        path: Path to test_cases.json.

    Returns:
        List of test case dicts.

    Raises:
        FileNotFoundError: If the test cases file does not exist.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"Test cases file not found: {path}. "
            "Expected at eval/test_cases.json from project root."
        )
    return json.loads(path.read_text(encoding="utf-8"))


# --- Report helpers ----------------------------------------------------------

def extract_findings_text(report: CodeReviewReport, category: str) -> str:
    """Flatten all findings from a given category into a single string.

    Args:
        report: The CodeReviewReport returned by the pipeline.
        category: Agent category to extract ('security', 'style', 'logic').

    Returns:
        Space-joined string of all issue + suggestion + source texts.
    """
    parts = []
    for review in report.reviews:
        if review.agent_name != category:
            continue
        for finding in review.findings:
            parts.append(f"{finding.issue} {finding.suggestion} {finding.source}")
    return " ".join(parts) if parts else ""


def extract_retrieval_context(report: CodeReviewReport, category: str) -> list[str]:
    """Return sources_consulted for the given agent category.

    Args:
        report: The CodeReviewReport returned by the pipeline.
        category: Agent category to extract sources for.

    Returns:
        List of source strings consulted by the agent.
    """
    for review in report.reviews:
        if review.agent_name == category:
            return review.sources_consulted
    return []


def check_keyword_match(report: CodeReviewReport, expected_keywords: list[str]) -> bool:
    """Check if any expected keyword appears anywhere in the report findings.

    Checks all issue, suggestion, and source fields across all agents,
    case-insensitively.

    Args:
        report: The CodeReviewReport to search.
        expected_keywords: List of substrings to look for.

    Returns:
        True if at least one keyword is found.
    """
    all_text = " ".join(
        f"{f.issue} {f.suggestion} {f.source}"
        for review in report.reviews
        for f in review.findings
    ).lower()

    return any(kw.lower() in all_text for kw in expected_keywords)


def check_severity_match(
    report: CodeReviewReport,
    expected_category: str,
    expected_severity: str,
) -> bool:
    """Check if any finding matches both the expected category and severity.

    Args:
        report: The CodeReviewReport to inspect.
        expected_category: Expected finding category ('security', 'style', 'logic').
        expected_severity: Expected finding severity ('critical', 'warning', 'info').

    Returns:
        True if a matching finding is found.
    """
    return any(
        f.category == expected_category and f.severity == expected_severity
        for review in report.reviews
        for f in review.findings
    )


# --- DeepEval integration ----------------------------------------------------

def build_test_case(
    code: str,
    report: CodeReviewReport,
    category: str,
) -> LLMTestCase:
    """Build a DeepEval LLMTestCase from a code snippet and review report.

    Args:
        code: The original code snippet submitted for review.
        report: The CodeReviewReport returned by the pipeline.
        category: Agent category this test case targets.

    Returns:
        LLMTestCase ready for DeepEval metric evaluation.
    """
    actual_output = extract_findings_text(report, category)
    retrieval_context = extract_retrieval_context(report, category)

    # DeepEval requires non-empty strings — fall back gracefully.
    if not actual_output:
        actual_output = "No findings returned by the agent."
    if not retrieval_context:
        retrieval_context = ["No context retrieved."]

    return LLMTestCase(
        input=code,
        actual_output=actual_output,
        retrieval_context=retrieval_context,
    )


def run_metrics(test_case: LLMTestCase) -> dict[str, float]:
    """Run all three DeepEval metrics against a test case.

    Args:
        test_case: Populated LLMTestCase.

    Returns:
        Dict with keys 'answer_relevancy', 'faithfulness', 'hallucination'.
    """
    relevancy = AnswerRelevancyMetric(threshold=RELEVANCY_THRESHOLD)
    faithfulness = FaithfulnessMetric(threshold=FAITHFULNESS_THRESHOLD)
    hallucination = HallucinationMetric(threshold=HALLUCINATION_THRESHOLD)

    relevancy.measure(test_case)
    faithfulness.measure(test_case)
    hallucination.measure(test_case)

    return {
        "answer_relevancy": round(relevancy.score, 4),
        "faithfulness": round(faithfulness.score, 4),
        "hallucination": round(hallucination.score, 4),
    }


# --- Aggregation -------------------------------------------------------------

def aggregate(results: list[dict]) -> dict:
    """Compute per-category and overall pass rates and average metric scores.

    Args:
        results: List of per-test result dicts.

    Returns:
        Summary dict with overall and per-category statistics.
    """
    categories = ["security", "style", "logic"]
    by_category = {}

    for cat in categories:
        cat_results = [r for r in results if r["category"] == cat]
        if not cat_results:
            continue
        passed = sum(1 for r in cat_results if r["passed"])
        by_category[cat] = {
            "total": len(cat_results),
            "passed": passed,
            "pass_rate": round(passed / len(cat_results), 4),
            "avg_relevancy": round(
                sum(r["answer_relevancy"] for r in cat_results) / len(cat_results), 4
            ),
            "avg_faithfulness": round(
                sum(r["faithfulness"] for r in cat_results) / len(cat_results), 4
            ),
            "avg_hallucination": round(
                sum(r["hallucination"] for r in cat_results) / len(cat_results), 4
            ),
        }

    total = len(results)
    passed_total = sum(1 for r in results if r["passed"])

    return {
        "total": total,
        "passed": passed_total,
        "pass_rate": round(passed_total / total, 4) if total else 0.0,
        "avg_relevancy": round(sum(r["answer_relevancy"] for r in results) / total, 4),
        "avg_faithfulness": round(sum(r["faithfulness"] for r in results) / total, 4),
        "avg_hallucination": round(sum(r["hallucination"] for r in results) / total, 4),
        "by_category": by_category,
    }


# --- Output ------------------------------------------------------------------

def save_results(results: list[dict], summary: dict, output_dir: Path) -> Path:
    """Persist evaluation results to a timestamped JSON file.

    Args:
        results: Per-test result dicts.
        summary: Aggregated summary from aggregate().
        output_dir: Directory to write results into.

    Returns:
        Path to the written file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"eval_{timestamp}.json"

    payload = {
        "timestamp": datetime.now().isoformat(),
        "summary": summary,
        "results": results,
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def print_summary_table(summary: dict) -> None:
    """Print a formatted summary table to stdout.

    Args:
        summary: Output of aggregate().
    """
    col_w = [10, 7, 8, 7, 15, 17, 18]
    headers = ["Category", "Total", "Passed", "Pass%", "Avg Relevancy", "Avg Faithfulness", "Avg Hallucination"]
    separator = "-" * sum(col_w)

    def row(cells):
        return "".join(str(c).ljust(w) for c, w in zip(cells, col_w))

    print("\n" + separator)
    print(row(headers))
    print(separator)

    for cat, stats in summary["by_category"].items():
        print(row([
            cat,
            stats["total"],
            stats["passed"],
            f"{stats['pass_rate'] * 100:.0f}%",
            stats["avg_relevancy"],
            stats["avg_faithfulness"],
            stats["avg_hallucination"],
        ]))

    print(separator)
    print(row([
        "OVERALL",
        summary["total"],
        summary["passed"],
        f"{summary['pass_rate'] * 100:.0f}%",
        summary["avg_relevancy"],
        summary["avg_faithfulness"],
        summary["avg_hallucination"],
    ]))
    print(separator + "\n")


# --- Runner ------------------------------------------------------------------

def run_all(test_cases: list[dict]) -> list[dict]:
    """Run the full evaluation loop over all test cases.

    Args:
        test_cases: List of test case dicts loaded from test_cases.json.

    Returns:
        List of per-test result dicts.
    """
    results = []

    for tc in test_cases:
        tc_id = tc["id"]
        print(f"  {tc_id} ... ", end="", flush=True)

        try:
            report = run_review(code=tc["code"], language="python")

            keyword_match = check_keyword_match(report, tc["expected_keywords"])
            severity_match = check_severity_match(
                report, tc["expected_category"], tc["expected_severity"]
            )
            deepeval_case = build_test_case(tc["code"], report, tc["category"])
            metrics = run_metrics(deepeval_case)

            passed = (
                keyword_match
                and severity_match
                and metrics["answer_relevancy"] >= RELEVANCY_THRESHOLD
                and metrics["faithfulness"] >= FAITHFULNESS_THRESHOLD
                and metrics["hallucination"] <= HALLUCINATION_THRESHOLD
            )

            result = {
                "id": tc_id,
                "category": tc["category"],
                "keyword_match": keyword_match,
                "severity_match": severity_match,
                "passed": passed,
                **metrics,
            }

        except Exception:
            logger.exception(f"Eval failed for {tc_id}")
            result = {
                "id": tc_id,
                "category": tc["category"],
                "keyword_match": False,
                "severity_match": False,
                "passed": False,
                "answer_relevancy": 0.0,
                "faithfulness": 0.0,
                "hallucination": 1.0,
                "error": "pipeline exception",
            }

        results.append(result)
        status = "PASS" if result["passed"] else "FAIL"
        print(status)

    return results


# --- Entry point -------------------------------------------------------------

if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()

    logging.basicConfig(level=logging.WARNING, stream=sys.stdout)

    print("Loading test cases...")
    test_cases = load_test_cases()
    print(f"Loaded {len(test_cases)} test cases.\n")

    print("Running evaluations...")
    results = run_all(test_cases)

    summary = aggregate(results)
    output_path = save_results(results, summary, RESULTS_DIR)

    print_summary_table(summary)
    print(f"Full results saved to: {output_path}")
