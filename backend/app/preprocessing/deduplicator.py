"""Remove repeated copies of the same review, never merely similar reviews."""

from collections.abc import Iterator


def _keys(record: dict) -> Iterator[tuple[str, tuple]]:
    if record["review_link"]:
        yield "review_link", (record["review_link"],)
    author = record["reviewer_id"] or record["reviewer_name"]
    when = record["review_datetime_utc"]
    if author and when:
        text = " ".join((record["cleaned_review"] or "").casefold().split())
        # `reviews_id` identifies the gym's review feed, so it only scopes the key.
        scope = record["source"].get("place_id") or record["source"].get("reviews_id") or ""
        yield "author_text_date", (scope, author, text, when, record["rating"])


def deduplicate(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """A review_id is authoritative. Link and author+text+date are used only when an ID is missing."""
    by_id: dict[str, dict] = {}
    by_key: dict[tuple, dict] = {}
    removed: set[int] = set()
    duplicates = []

    # Rows with an ID go first, so an ID-less copy is matched against them.
    for record in sorted(records, key=lambda r: r["review_id"] is None):
        rid = record["review_id"]
        match, reason = None, ""
        if rid is not None:
            if rid in by_id:
                match = by_id[rid]
                same = (match["original_review"], match["rating"]) == (
                    record["original_review"], record["rating"])
                reason = "duplicate_review_id" if same else "duplicate_review_id_conflicting_content"
        else:
            for kind, values in _keys(record):
                if (kind, values) in by_key:
                    match, reason = by_key[kind, values], f"duplicate_{kind}"
                    break
        if match:
            record["reason"] = f"{reason}: same review as source row {match['source_row']}"
            duplicates.append(record)
            removed.add(id(record))
            continue
        if rid is not None:
            by_id[rid] = record
        for key in _keys(record):
            by_key.setdefault(key, record)

    kept = [r for r in records if id(r) not in removed]
    return kept, duplicates
