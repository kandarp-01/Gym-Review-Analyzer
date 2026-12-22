from typing import Any, Literal

from pydantic import BaseModel


class RunStatus(BaseModel):
    state: Literal["idle", "running", "completed", "failed"] = "idle"
    stage: str | None = None
    error: str | None = None


class LatestRunCompleteness(BaseModel):
    status: Literal["complete", "partial", "failed", "unknown"] = "unknown"
    input_reviews: int | None = None
    classification_failures: int = 0
    sentiment_failures: int = 0
    classified_reviews: int | None = None
    sentiment_processed_reviews: int | None = None


class LatestRunMetadata(BaseModel):
    generated_at: str | None = None
    completeness: LatestRunCompleteness
    failure_counts: dict[Literal["classification", "sentiment", "summaries"], int] = {}
    failed_summary_names: list[str] = []


class LatestAnalysisRun(BaseModel):
    execution: RunStatus
    completeness_status: Literal["complete", "partial", "failed", "unknown"] = "unknown"
    run: LatestRunMetadata | None = None
    has_successful_analysis: bool
    metadata_state: Literal["available", "missing", "malformed", "incomplete"]


class Review(BaseModel):
    review_id: str
    gym_name: str | None
    reviewer_name: str | None
    reviewer_id: str | None
    original_review: str | None
    cleaned_review: str | None
    has_text: bool
    rating: int | None
    review_date: str | None
    review_datetime_utc: str | None
    owner_response: str | None
    review_likes: int | None
    review_link: str | None
    source_row: int
    warnings: list[str]
    source: dict[str, Any]


class ReviewPage(BaseModel):
    items: list[Review]
    total: int
    page: int
    page_size: int
    total_pages: int
