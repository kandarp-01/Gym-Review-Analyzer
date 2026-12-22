"""Split records into accepted and rejected. Recoverable problems become warnings."""

import hashlib

from app.preprocessing.review_normalizer import nullable


def _generated_id(record: dict) -> str:
    parts = [record.get(k) or "" for k in
             ("reviewer_id", "reviewer_name", "review_datetime_utc", "cleaned_review")]
    parts.append(str(record["rating"]))
    return "gen_" + hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:24]


def validate(records: list[dict]) -> tuple[list[dict], list[dict]]:
    accepted, rejected = [], []
    for record in records:
        raw_rating = nullable(record["source"].get("review_rating", ""))
        if not record["has_text"] and record["rating"] is None:
            detail = f"invalid rating {raw_rating!r}" if raw_rating else "no rating"
            record["reason"] = f"no_usable_content: no review text and {detail}"
            rejected.append(record)
            continue

        w = record["warnings"]
        if not record["has_text"]:
            w.append("empty_review_text")
        if record["rating"] is None:
            w.append("invalid_rating" if raw_rating else "missing_rating")
        if record["review_date"] is None:
            has_date = any(nullable(record["source"].get(c, ""))
                           for c in ("review_timestamp", "review_datetime_utc"))
            w.append("invalid_date" if has_date else "missing_date")
        if nullable(record["source"].get("review_likes", "")) and record["review_likes"] is None:
            w.append("invalid_review_likes")
        if record["review_id"] is None:
            w.append("missing_review_id")
        accepted.append(record)
    return accepted, rejected


def assign_missing_ids(records: list[dict]) -> None:
    seen: set[str] = set()
    for record in records:
        if record["review_id"] is None:
            base = candidate = _generated_id(record)
            n = 1
            while candidate in seen:
                n += 1
                candidate = f"{base}_{n}"
            record["review_id"] = candidate
        seen.add(record["review_id"])
