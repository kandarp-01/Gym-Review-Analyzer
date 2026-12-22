import json

import pandas as pd
import pytest

from app.preprocessing import preprocessing_pipeline as pipeline
from app.preprocessing.csv_loader import load_dataset
from app.preprocessing.data_inspector import inspect_dataset
from tests.conftest import make_row


@pytest.fixture
def mixed(write_csv):
    return write_csv([
        make_row(),
        make_row(),
        make_row(review_id="r2", review_text="", review_rating="3"),
        make_row(review_id="r3", review_text="", review_rating="11"),
        make_row(review_id="r4", review_text="Dirty showers", review_rating="1"),
    ])


def test_inspection(mixed):
    report = inspect_dataset(load_dataset(mixed))
    assert report["total_records"] == 5
    assert report["total_columns"] == 33
    assert report["missing_values"]["review_text"] == {"count": 2, "percent": 40.0}
    assert report["exact_duplicate_rows"] == 1
    assert report["unique_review_ids"] == 4
    assert report["invalid_ratings"] == 1
    assert report["empty_review_text"] == 2
    assert report["valid_review_count"] == 3
    assert report["rating_distribution"] == {"1": 1, "2": 0, "3": 1, "4": 0, "5": 2}
    assert report["review_date_distribution"] == {"2024-06": 5}


def test_pipeline_outputs_and_accounting(settings, mixed):
    before = mixed.read_bytes()
    report = pipeline.run_pipeline(settings)
    assert (report["input_record_count"], report["valid_record_count"],
            report["duplicate_count"], report["rejected_record_count"]) == (5, 3, 1, 1)
    assert report["valid_rating_only"] == 1
    out = settings.processed_dir
    assert len(json.loads((out / "cleaned_reviews.json").read_text())) == 3
    assert len(pd.read_csv(out / "cleaned_reviews.csv")) == 3
    excluded = json.loads((settings.reports_dir / "excluded_records.json").read_text())
    assert len(excluded["rejected"]) == len(excluded["duplicates"]) == 1
    assert mixed.read_bytes() == before


def test_generated_ids_are_unique_and_stable(settings, write_csv):
    row = make_row(review_id="", author_id="", author_title="")
    write_csv([row, row])
    ids = []
    for _ in range(2):
        pipeline.run_pipeline(settings)
        data = json.loads((settings.processed_dir / "cleaned_reviews.json").read_text())
        ids.append([r["review_id"] for r in data])
    assert ids[0] == ids[1] and len(set(ids[0])) == 2


def test_failed_write_leaves_previous_outputs_intact(settings, mixed, monkeypatch):
    pipeline.run_pipeline(settings)
    target = settings.processed_dir / "cleaned_reviews.json"
    before = target.read_bytes()

    def boom(*_, **__):
        raise OSError("disk full")

    monkeypatch.setattr(pd.DataFrame, "to_csv", boom)
    with pytest.raises(OSError):
        pipeline.run_pipeline(settings)
    assert target.read_bytes() == before
    assert not list(settings.data_dir.rglob("*.tmp"))
