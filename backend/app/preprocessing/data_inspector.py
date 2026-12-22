"""Data quality report for the raw dataset. Read-only."""

from collections import Counter

import pandas as pd

from app.preprocessing.csv_loader import LoadResult
from app.preprocessing.review_normalizer import NULL_TOKENS, normalize


def _inferred_type(values: pd.Series) -> str:
    if values.empty:
        return "empty"
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().all():
        return "integer" if values.str.fullmatch(r"\s*-?\d+\s*").all() else "float"
    return "string"


def inspect_dataset(loaded: LoadResult) -> dict:
    df = loaded.df
    missing = df.apply(lambda s: s.str.strip().str.lower().isin(NULL_TOKENS))
    counts = missing.sum()
    total = len(df)
    records = normalize(df, Counter())
    ids = [r["review_id"] for r in records if r["review_id"]]
    raw_rating_present = (
        ~missing["review_rating"]).tolist()

    return {
        "total_records": total + len(loaded.malformed_rows),
        "parsed_records": total,
        "malformed_rows": len(loaded.malformed_rows),
        "encoding": loaded.encoding,
        "total_columns": len(df.columns),
        "column_names": list(df.columns),
        "missing_expected_columns": loaded.missing_columns,
        "unexpected_columns": loaded.unexpected_columns,
        "data_types": {c: _inferred_type(df[c][~missing[c]]) for c in df.columns},
        "missing_values": {
            c: {"count": int(counts[c]), "percent": round(100 * counts[c] / total, 2) if total else 0.0}
            for c in df.columns
        },
        "exact_duplicate_rows": int(df.duplicated().sum()),
        "unique_review_ids": len(set(ids)),
        "duplicate_review_ids": len(ids) - len(set(ids)),
        "unique_reviews_id_values": (
            int(df["reviews_id"][~missing["reviews_id"]].nunique()) if "reviews_id" in df else None
        ),
        "invalid_ratings": sum(
            present and r["rating"] is None for present, r in zip(raw_rating_present, records)),
        "empty_review_text": sum(not r["has_text"] for r in records),
        "valid_review_count": sum(r["has_text"] and r["rating"] is not None for r in records),
        "rating_distribution": {
            str(n): sum(r["rating"] == n for r in records) for n in range(1, 6)},
        "review_date_distribution": dict(sorted(
            Counter(r["review_date"][:7] for r in records if r["review_date"]).items())),
    }
