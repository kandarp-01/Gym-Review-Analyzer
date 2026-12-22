"""load -> inspect -> normalize -> validate -> deduplicate -> write outputs."""

import json
import logging
import os
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.config import Settings
from app.preprocessing.csv_loader import load_dataset
from app.preprocessing.data_inspector import inspect_dataset
from app.preprocessing.deduplicator import deduplicate
from app.preprocessing.review_normalizer import normalize
from app.preprocessing.review_validator import assign_missing_ids, validate

logger = logging.getLogger(__name__)


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _flatten(record: dict) -> dict:
    flat = {k: v for k, v in record.items() if k not in ("source", "warnings")}
    flat["warnings"] = ";".join(record["warnings"])
    flat.update({f"src_{k}": v for k, v in record["source"].items()})
    return flat


def run_pipeline(settings: Settings, on_stage: Callable[[str], None] = lambda _: None) -> dict:
    started = time.perf_counter()

    on_stage("loading")
    loaded = load_dataset(settings.input_path)
    on_stage("inspecting")
    inspection = inspect_dataset(loaded)
    on_stage("normalizing")
    cleaning_stats: Counter = Counter()
    records = normalize(loaded.df, cleaning_stats)
    on_stage("validating")
    accepted, invalid = validate(records)
    on_stage("deduplicating")
    kept, duplicates = deduplicate(accepted)
    assign_missing_ids(kept)

    rejected = loaded.malformed_rows + [
        {"source_row": r["source_row"], "reason": r["reason"], "raw": r["source"]} for r in invalid
    ]
    removed_duplicates = [
        {"source_row": r["source_row"], "reason": r["reason"], "raw": r["source"]} for r in duplicates
    ]
    input_count = len(loaded.df) + len(loaded.malformed_rows)
    if len(kept) + len(rejected) + len(duplicates) != input_count:
        raise RuntimeError("Record accounting mismatch; refusing to write outputs.")

    def reasons(rows: list[dict]) -> dict:
        return dict(Counter(r["reason"].split(":")[0] for r in rows))

    report = {
        "input_file": settings.input_path.name,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "input_record_count": input_count,
        "valid_record_count": len(kept),
        "valid_with_text": sum(r["has_text"] for r in kept),
        "valid_rating_only": sum(not r["has_text"] for r in kept),
        "duplicate_count": len(duplicates),
        "duplicate_reasons": reasons(removed_duplicates),
        "rejected_record_count": len(rejected),
        "rejection_reasons": reasons(rejected),
        "validation_warnings": dict(Counter(w for r in kept for w in r["warnings"])),
        "validation_errors": [{k: r[k] for k in ("source_row", "reason")} for r in rejected],
        "missing_field_statistics": inspection["missing_values"],
        "cleaning_statistics": dict(cleaning_stats),
    }

    on_stage("writing")
    out = settings.processed_dir
    out.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    targets = {
        out / "cleaned_reviews.json": lambda p: _write_json(p, kept),
        out / "cleaned_reviews.csv": lambda p: pd.DataFrame(
            [_flatten(r) for r in kept], dtype=object).to_csv(p, index=False, encoding="utf-8-sig"),
        settings.reports_dir / "data_quality_report.json": lambda p: _write_json(p, inspection),
        settings.reports_dir / "excluded_records.json": lambda p: _write_json(
            p, {"rejected": rejected, "duplicates": removed_duplicates}),
    }
    # Write everything to temp files first, so a failure leaves the previous run intact.
    temps = {path: path.with_name(path.name + ".tmp") for path in targets}
    report_path = out / "preprocessing_report.json"
    temps[report_path] = report_path.with_name(report_path.name + ".tmp")
    try:
        for path, write in targets.items():
            write(temps[path])
        report["processing_duration_seconds"] = round(time.perf_counter() - started, 3)
        _write_json(temps[report_path], report)
        for path, temp in temps.items():
            os.replace(temp, path)
    finally:
        for temp in temps.values():
            temp.unlink(missing_ok=True)

    logger.info("Preprocessing done: %s in, %s valid, %s duplicates, %s rejected",
                input_count, len(kept), len(duplicates), len(rejected))
    return report
