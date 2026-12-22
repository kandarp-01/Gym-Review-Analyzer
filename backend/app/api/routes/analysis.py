from fastapi import APIRouter, BackgroundTasks, Query, Request
from pydantic import ValidationError

from app.analytics import queries
from app.exceptions import ResultsNotFoundError
from app.schemas.analysis import DimensionName, Sentiment
from app.schemas.preprocessing import LatestAnalysisRun, LatestRunMetadata, RunStatus
from app.services.preprocessing_service import read_result

router = APIRouter(prefix="/api", tags=["analysis"])


def _analysis(request: Request) -> dict:
    path = request.app.state.analysis.settings.processed_dir / "analysis.json"
    analysis = read_result(path, "No analysis results yet. Run POST /api/analysis/run first.")
    # Older analysis.json files predate image projection. Enrich in memory from the
    # original normalized records; do not rewrite the analysis or invoke the LLM.
    try:
        source_reviews = read_result(request.app.state.analysis.settings.processed_dir / "cleaned_reviews.json")
    except (ResultsNotFoundError, ValueError, OSError, TypeError):
        return analysis
    if not isinstance(source_reviews, list):
        return analysis
    # Only unique, nonblank IDs are safe join keys. Ambiguous IDs are deliberately skipped.
    candidates = {}
    ambiguous = set()
    for source_review in source_reviews:
        if not isinstance(source_review, dict):
            continue
        rid = source_review.get("review_id")
        if not isinstance(rid, str) or not rid.strip():
            continue
        if rid in candidates:
            ambiguous.add(rid)
        else:
            candidates[rid] = source_review.get("source")
    images_by_id = {rid: source for rid, source in candidates.items()
                    if rid not in ambiguous and isinstance(source, dict)}
    enriched = dict(analysis)
    enriched["reviews"] = [
        {
            **review,
            **{key: source.get(key) for key in ("review_img_urls", "review_img_url") if key in source},
        }
        for review in analysis.get("reviews", [])
        if isinstance(review, dict)
        for source in [images_by_id.get(review.get("review_id"), {})]
    ]
    return enriched


@router.post("/analysis/run", status_code=202)
def run(request: Request, tasks: BackgroundTasks) -> RunStatus:
    service = request.app.state.analysis
    status, llm = service.claim_run()
    tasks.add_task(service.execute, llm)
    return status


@router.get("/analysis/status")
def status(request: Request) -> RunStatus:
    return request.app.state.analysis.status


@router.get("/analysis/latest", response_model=LatestAnalysisRun)
def latest_run(request: Request) -> LatestAnalysisRun:
    path = request.app.state.analysis.settings.processed_dir / "analysis_run_status.json"
    execution = request.app.state.analysis.status
    has_success = (request.app.state.analysis.settings.processed_dir / "analysis.json").exists()
    base = {"execution": execution, "has_successful_analysis": has_success}
    if execution.state == "running":
        return LatestAnalysisRun(**base, metadata_state="incomplete")
    try:
        metadata = read_result(path)
    except ResultsNotFoundError:
        return LatestAnalysisRun(**base, metadata_state="missing")
    except (ValueError, OSError):
        return LatestAnalysisRun(**base, metadata_state="malformed")
    completeness = metadata.get("completeness")
    failures = metadata.get("failures")
    if not isinstance(completeness, dict) or not isinstance(failures, dict):
        return LatestAnalysisRun(**base, metadata_state="incomplete")
    persisted_status = completeness.get("status")
    # No run ID or timestamp exists on RunStatus. During execution, and when terminal
    # states disagree, do not combine metadata that may belong to another run.
    if execution.state == "failed" and persisted_status != "failed":
        return LatestAnalysisRun(**base, metadata_state="incomplete")
    if execution.state == "completed" and persisted_status not in {"complete", "partial"}:
        return LatestAnalysisRun(**base, metadata_state="incomplete")
    run_data = {
        "generated_at": metadata.get("generated_at"),
        "completeness": {key: completeness[key] for key in (
            "status", "input_reviews", "classification_failures", "sentiment_failures",
            "classified_reviews", "sentiment_processed_reviews") if key in completeness},
        "failure_counts": {key: len(value) for key, value in failures.items()
                           if key in {"classification", "sentiment", "summaries"}
                           and isinstance(value, dict)},
        "failed_summary_names": [name for name in failures.get("summaries", {})
                                 if isinstance(name, str)] if isinstance(failures.get("summaries"), dict) else [],
    }
    valid = run_data["completeness"].get("status") in {"complete", "partial", "failed"}
    if not valid:
        return LatestAnalysisRun(**base, metadata_state="incomplete")
    try:
        run = LatestRunMetadata.model_validate(run_data)
    except ValidationError:
        return LatestAnalysisRun(**base, metadata_state="incomplete")
    return LatestAnalysisRun(**base, run=run, completeness_status=run.completeness.status,
                             metadata_state="available")


@router.get("/analytics/overview")
def overview(request: Request) -> dict:
    analysis = _analysis(request)
    try:
        processed_at = request.app.state.preprocessing.report()["processed_at"]
    except ResultsNotFoundError:
        processed_at = None
    return queries.overview(analysis, processed_at)


@router.get("/analytics/dimensions")
def dimensions(request: Request) -> list[dict]:
    return queries.dimensions(_analysis(request))


@router.get("/analytics/report")
def report(request: Request) -> dict:
    return {"report": _analysis(request)["report"]}


@router.get("/analytics/reviews")
def reviews(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=200),
    rating: int | None = Query(None, ge=1, le=5),
    sentiment: Sentiment | None = None,
    dimension: DimensionName | None = None,
    review_id: list[str] | None = Query(None),
) -> dict:
    return queries.search_reviews(
        _analysis(request), page=page, page_size=page_size, search=search, rating=rating,
        sentiment=sentiment, dimension=dimension, review_ids=review_id,
    )
