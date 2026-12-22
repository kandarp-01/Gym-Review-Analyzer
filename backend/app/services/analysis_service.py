"""Phases 2-5 orchestration. Publishes one analysis.json atomically when a run finishes."""

import json
import logging
import os
import threading
from collections.abc import Callable
from datetime import datetime, timezone

from app.classification.classifier import classify
from app.config import Settings
from app.exceptions import AppError, LLMFatalError, LLMResponseError, ResultsNotFoundError, RunInProgressError
from app.llm.batching import Cache
from app.llm.service import OllamaLLM, StructuredLLM
from app.schemas.analysis import DIMENSIONS, SENTIMENTS
from app.schemas.preprocessing import RunStatus
from app.sentiment.analyzer import analyze_sentiment
from app.summarization.summarizer import summarize_dimension, summarize_overall

logger = logging.getLogger(__name__)


def _persist_run_metadata(processed, metadata: dict) -> None:
    target = processed / "analysis_run_status.json"
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def run_analysis(settings: Settings, llm: StructuredLLM, on_stage: Callable[[str], None]) -> dict:
    processed = settings.processed_dir
    try:
        reviews = json.loads((processed / "cleaned_reviews.json").read_text(encoding="utf-8"))
        preprocessing = json.loads((processed / "preprocessing_report.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ResultsNotFoundError("No processed reviews. Run POST /api/preprocessing/run first.") from None

    cache = Cache(processed / "llm_cache.sqlite3")
    texts = {r["review_id"]: r["cleaned_review"] for r in reviews if r["has_text"]}

    def progress(stage: str) -> Callable[[int, int], None]:
        return lambda done, total: on_stage(f"{stage} ({done}/{total} reviews)")

    classified, classification_failures = classify(texts, llm, cache, settings, progress("classifying"))
    if texts and not classified:
        failed = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model": llm.model,
            "source_processed_at": preprocessing["processed_at"],
            "completeness": {"status": "failed", "input_reviews": len(texts),
                             "classification_failures": len(classification_failures),
                             "sentiment_failures": 0, "classified_reviews": 0,
                             "sentiment_processed_reviews": 0},
            "token_usage": dict(llm.usage),
            "failures": {"classification": classification_failures, "sentiment": {},
                         "summaries": {}},
            "dimensions": [], "report": None, "reviews": [],
        }
        _persist_run_metadata(processed, failed)
        raise LLMResponseError(
            "Classification failed for every review; previous results were left in place. "
            f"First error: {next(iter(classification_failures.values()))}")
    sentiments, sentiment_failures = analyze_sentiment(
        texts, classified, llm, cache, settings, progress("sentiment"))

    aliases = {rid: f"R{n}" for n, rid in enumerate(texts, 1)}
    ids_by_alias = {alias: rid for rid, alias in aliases.items()}

    dimensions, summary_failures = [], {}
    for name in DIMENSIONS:
        excerpts = [
            {"id": aliases[rid], "sentiment": d["sentiment"], "evidence": d["evidence"]}
            for rid, dims in sentiments.items() for d in dims if d["name"] == name
        ]
        entry = {
            "name": name, "review_count": len(excerpts), "summary": None,
            "distribution": {s: sum(e["sentiment"] == s for e in excerpts) for s in SENTIMENTS},
        }
        if excerpts:
            on_stage(f"summarizing: {name}")
            try:
                entry["summary"] = summarize_dimension(
                    name, excerpts, llm, cache, settings.summary_batch_size).model_dump()
            except LLMResponseError as exc:
                summary_failures[name] = str(exc)
        dimensions.append(entry)

    report = None
    summarized = [d for d in dimensions if d["summary"]]
    if summarized:
        on_stage("writing overall report")
        try:
            report = summarize_overall(summarized, llm, cache).model_dump()
        except LLMResponseError as exc:
            summary_failures["Overall report"] = str(exc)

    # The model worked with aliases; store real review IDs.
    for holder in [d["summary"] for d in summarized] + ([report] if report else []):
        for value in holder.values():
            if isinstance(value, list):
                for point in value:
                    point["review_ids"] = [ids_by_alias[a] for a in point["review_ids"]]

    classified_count = len(classified)
    sentiment_count = len(sentiments)
    input_count = len(texts)
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": llm.model,
        "source_processed_at": preprocessing["processed_at"],
        "completeness": {
            "status": ("failed" if not report and (summary_failures or not input_count) else
                       "partial" if classification_failures or sentiment_failures or summary_failures else "complete"),
            "input_reviews": input_count,
            "classification_failures": len(classification_failures),
            "sentiment_failures": len(sentiment_failures),
            "classified_reviews": classified_count,
            "sentiment_processed_reviews": sentiment_count,
        },
        "token_usage": dict(llm.usage),
        "failures": {
            "classification": classification_failures,
            "sentiment": sentiment_failures,
            "summaries": summary_failures,
        },
        "dimensions": dimensions,
        "report": report,
        "reviews": [
            {**{k: r[k] for k in (
                "review_id", "gym_name", "reviewer_name", "original_review", "has_text", "rating",
                "review_date", "owner_response", "review_likes", "review_link")},
             "review_img_urls": r.get("source", {}).get("review_img_urls"),
             "review_img_url": r.get("source", {}).get("review_img_url"),
             "dimensions": sentiments.get(r["review_id"], [])}
            for r in reviews
        ],
    }
    target = processed / "analysis.json"
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    _persist_run_metadata(processed, {"generated_at": result["generated_at"],
        "completeness": result["completeness"], "failures": result["failures"]})
    logger.info("Analysis done. Token usage: %s", dict(llm.usage))
    return result


class AnalysisService:
    # shortcut: run state is in process memory, move it to shared storage if running >1 worker.
    def __init__(self, settings: Settings, llm_factory: Callable[[Settings], StructuredLLM] = OllamaLLM):
        self.settings = settings
        self.llm_factory = llm_factory
        self._lock = threading.Lock()
        self._status = RunStatus()

    @property
    def status(self) -> RunStatus:
        return self._status

    def claim_run(self) -> tuple[RunStatus, StructuredLLM]:
        with self._lock:
            if self._status.state == "running":
                raise RunInProgressError("Analysis is already running.")
            llm = self.llm_factory(self.settings)  # fails fast on a missing API key
            self._status = RunStatus(state="running", stage="queued")
            return self._status, llm

    def execute(self, llm: StructuredLLM) -> None:
        def persist_failed_run() -> None:
            metadata = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "completeness": {"status": "failed"},
                "failures": {"classification": {}, "sentiment": {}, "summaries": {}},
            }
            try:
                _persist_run_metadata(self.settings.processed_dir, metadata)
            except Exception:
                logger.exception("Could not persist failed analysis run metadata")

        def on_stage(stage: str) -> None:
            self._status = RunStatus(state="running", stage=stage)

        try:
            result = run_analysis(self.settings, llm, on_stage)
        except AppError as exc:
            logger.warning("Analysis failed: %s", exc)
            persist_failed_run()
            self._status = RunStatus(state="failed", error=str(exc))
        except Exception:
            logger.exception("Unexpected analysis failure")
            persist_failed_run()
            self._status = RunStatus(state="failed", error="Unexpected error; see server logs.")
        else:
            state = "failed" if result["completeness"]["status"] == "failed" else "completed"
            self._status = RunStatus(state=state)
