"""Run state and read access to preprocessing results."""

import json
import logging
import math
import threading
from functools import lru_cache
from pathlib import Path

from app.config import Settings
from app.exceptions import AppError, ResultsNotFoundError, RunInProgressError
from app.preprocessing.csv_loader import load_dataset
from app.preprocessing.data_inspector import inspect_dataset
from app.preprocessing.preprocessing_pipeline import run_pipeline
from app.schemas.preprocessing import ReviewPage, RunStatus

logger = logging.getLogger(__name__)


@lru_cache(maxsize=4)
def _load_json(path: Path, mtime_ns: int):
    return json.loads(path.read_text(encoding="utf-8"))


def read_result(path: Path, missing: str = "No preprocessing results yet. Run POST /api/preprocessing/run first."):
    try:
        return _load_json(path, path.stat().st_mtime_ns)
    except FileNotFoundError:
        raise ResultsNotFoundError(missing) from None


class PreprocessingService:
    # shortcut: run state is in process memory, move it to shared storage if running >1 worker.
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._status = RunStatus()

    @property
    def status(self) -> RunStatus:
        return self._status

    def claim_run(self) -> RunStatus:
        with self._lock:
            if self._status.state == "running":
                raise RunInProgressError("Preprocessing is already running.")
            self._status = RunStatus(state="running", stage="queued")
            return self._status

    def execute(self) -> None:
        def on_stage(stage: str) -> None:
            self._status = RunStatus(state="running", stage=stage)

        try:
            run_pipeline(self.settings, on_stage)
        except AppError as exc:
            logger.warning("Preprocessing failed: %s", exc)
            self._status = RunStatus(state="failed", error=str(exc))
        except Exception:
            logger.exception("Unexpected preprocessing failure")
            self._status = RunStatus(state="failed", error="Unexpected error; see server logs.")
        else:
            self._status = RunStatus(state="completed")

    def inspect(self) -> dict:
        return inspect_dataset(load_dataset(self.settings.input_path))

    def report(self) -> dict:
        return read_result(self.settings.processed_dir / "preprocessing_report.json")

    def reviews(self, page: int, page_size: int) -> ReviewPage:
        records = read_result(self.settings.processed_dir / "cleaned_reviews.json")
        start = (page - 1) * page_size
        return ReviewPage(
            items=records[start:start + page_size], total=len(records), page=page,
            page_size=page_size, total_pages=math.ceil(len(records) / page_size),
        )
