"""Read the raw dataset into an all-string DataFrame, quarantining malformed rows."""

import codecs
import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from app.exceptions import InputFileNotFoundError, InvalidDatasetError

EXPECTED_COLUMNS = """
query name google_id place_id location_link reviews_link reviews_per_score reviews rating
review_id review_pagination_id author_link author_title author_id author_image
author_reviews_count author_photos_count author_ratings_count review_text review_img_urls
review_photo_ids review_img_url review_questions owner_answer owner_answer_relative_time
owner_answer_timestamp owner_answer_timestamp_datetime_utc review_link review_rating
review_timestamp review_datetime_utc review_likes reviews_id
""".split()

REQUIRED_COLUMNS = ["review_text", "review_rating"]


@dataclass
class LoadResult:
    # Index of `df` is the 1-based row number in the source file (header = 1).
    df: pd.DataFrame
    encoding: str
    malformed_rows: list[dict] = field(default_factory=list)

    @property
    def missing_columns(self) -> list[str]:
        return [c for c in EXPECTED_COLUMNS if c not in self.df.columns]

    @property
    def unexpected_columns(self) -> list[str]:
        return [c for c in self.df.columns if c not in EXPECTED_COLUMNS]


def _decode(raw: bytes) -> tuple[str, str]:
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        candidates = ["utf-16"]
    else:
        # latin-1 accepts any byte sequence, so it must stay last.
        candidates = ["utf-8-sig", "cp1252", "latin-1"]
    for encoding in candidates:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise InvalidDatasetError("File could not be decoded as text.")


def _read_csv(path: Path) -> tuple[list[tuple[int, list[str]]], str]:
    text, encoding = _decode(path.read_bytes())
    if "\x00" in text:
        raise InvalidDatasetError("File contains NUL bytes; it does not look like a text CSV.")
    csv.field_size_limit(50_000_000)
    # strict: an unclosed quote would otherwise silently swallow the following rows.
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows, start = [], 1
    try:
        for row in reader:
            rows.append((start, row))
            start = reader.line_num + 1
    except csv.Error as exc:
        raise InvalidDatasetError(
            f"Corrupt CSV in the record starting at line {start}: {exc}. "
            "This is usually an unclosed or misplaced quote."
        ) from exc
    return rows, encoding


def _read_excel(path: Path) -> tuple[list[tuple[int, list[str]]], str]:
    try:
        frame = pd.read_excel(path, header=None, dtype=object, keep_default_na=False)
    except Exception as exc:
        raise InvalidDatasetError(f"Excel file could not be read: {exc}") from exc
    frame = frame.fillna("").astype(str)
    return [(i + 1, row) for i, row in enumerate(frame.values.tolist())], "excel"


def load_dataset(path: Path) -> LoadResult:
    if not path.is_file():
        raise InputFileNotFoundError(f"Input file not found: {path.name} (expected in data/raw/).")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        rows, encoding = _read_csv(path)
    elif suffix == ".xlsx":
        rows, encoding = _read_excel(path)
    else:
        raise InvalidDatasetError(f"Unsupported file type '{suffix}'. Use .csv or .xlsx.")

    rows = [(n, r) for n, r in rows if any(cell.strip() for cell in r)]
    if not rows:
        raise InvalidDatasetError("The file is empty.")

    (_, header), body = rows[0], rows[1:]
    header = [h.strip().lower() for h in header]
    duplicated = sorted({h for h in header if header.count(h) > 1})
    if duplicated:
        raise InvalidDatasetError(f"Duplicate column names in header: {duplicated}")
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise InvalidDatasetError(f"Required columns missing: {missing}. Found: {header}")
    if not body:
        raise InvalidDatasetError("The file has a header but no data rows.")

    good, numbers, malformed = [], [], []
    for number, row in body:
        if len(row) == len(header):
            good.append(row)
            numbers.append(number)
        else:
            malformed.append({
                "source_row": number,
                "reason": f"malformed_row: expected {len(header)} fields, got {len(row)}",
                "raw": row,
            })
    df = pd.DataFrame(good, columns=header, index=numbers, dtype=object)
    return LoadResult(df=df, encoding=encoding, malformed_rows=malformed)
