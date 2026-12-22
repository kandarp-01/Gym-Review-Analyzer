import csv
from pathlib import Path

import pytest

from app.config import Settings
from app.preprocessing.csv_loader import EXPECTED_COLUMNS


def make_row(**overrides: str) -> dict:
    row = dict.fromkeys(EXPECTED_COLUMNS, "")
    row.update(
        name="Test Gym", place_id="place-1", reviews_id="feed-1", rating="4.3",
        review_id="r1", author_title="Asha", author_id="a1", review_text="Great trainers",
        review_rating="5", review_timestamp="1717243200", review_likes="2",
    )
    row.update(overrides)
    return row


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    (tmp_path / "raw").mkdir()
    return Settings(data_dir=tmp_path, input_filename="reviews.csv", log_level="INFO")


@pytest.fixture
def write_csv(settings: Settings):
    def write(rows: list[dict], encoding: str = "utf-8") -> Path:
        with settings.input_path.open("w", newline="", encoding=encoding) as f:
            writer = csv.DictWriter(f, fieldnames=EXPECTED_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        return settings.input_path

    return write
