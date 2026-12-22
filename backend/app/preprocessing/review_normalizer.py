"""Map Outscraper columns to the internal review schema. Unparseable values become None."""

import re
from collections import Counter
from datetime import datetime, timezone

import pandas as pd

from app.preprocessing.text_cleaner import clean_text

NULL_TOKENS = {"", "nan", "none", "null", "nat", "n/a", "<na>"}

# internal field -> source column. Note: `rating` in the source is the gym's average;
# the individual review's stars are in `review_rating`.
TEXT_FIELDS = {
    "gym_name": "name",
    "reviewer_name": "author_title",
    "reviewer_id": "author_id",
    "owner_response": "owner_answer",
    "review_link": "review_link",
}

DATE_FORMATS = ["%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"]
MIN_DATE = datetime(2000, 1, 1, tzinfo=timezone.utc)


def nullable(value: str) -> str | None:
    return None if value.strip().lower() in NULL_TOKENS else value


def parse_rating(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        number = float(value.strip().replace(",", "."))
    except ValueError:
        return None
    return int(number) if number in (1, 2, 3, 4, 5) else None


def parse_count(value: str | None) -> int | None:
    if value is None or not re.fullmatch(r"\s*\d+(\.0+)?\s*", value):
        return None
    return int(float(value))


def parse_datetime(timestamp: str | None, text: str | None) -> datetime | None:
    """Prefer the unambiguous Unix timestamp, fall back to the formatted UTC string."""
    candidates = []
    if timestamp:
        try:
            candidates.append(datetime.fromtimestamp(float(timestamp), tz=timezone.utc))
        except (ValueError, OverflowError, OSError):
            pass
    if text:
        for fmt in DATE_FORMATS:
            try:
                candidates.append(datetime.strptime(text.strip(), fmt).replace(tzinfo=timezone.utc))
                break
            except ValueError:
                continue
    now = datetime.now(timezone.utc)
    return next((d for d in candidates if MIN_DATE <= d <= now), None)


def normalize(df: pd.DataFrame, cleaning_stats: Counter) -> list[dict]:
    records = []
    for source_row, raw in zip(df.index, df.to_dict("records")):
        get = lambda col: nullable(raw.get(col, ""))  # noqa: E731
        original = get("review_text")
        cleaned = (clean_text(original, cleaning_stats) or None) if original else None
        when = parse_datetime(get("review_timestamp"), get("review_datetime_utc"))
        record = {
            "review_id": (get("review_id") or "").strip() or None,
            **{k: (v.strip() if (v := get(col)) else None) for k, col in TEXT_FIELDS.items()},
            "original_review": original,
            "cleaned_review": cleaned,
            "has_text": cleaned is not None,
            "rating": parse_rating(get("review_rating")),
            "review_date": when.date().isoformat() if when else None,
            "review_datetime_utc": when.isoformat() if when else None,
            "review_likes": parse_count(get("review_likes")),
            "source_row": int(source_row),
            # Every source column, untouched, so no metadata is lost.
            "source": raw,
            "warnings": [],
        }
        records.append(record)
    return records
