"""Read models for the dashboard, computed from analysis.json. All numbers come from here, not React."""

from collections import Counter
from math import ceil

from app.schemas.analysis import SENTIMENTS


def overview(analysis: dict, current_processed_at: str | None) -> dict:
    reviews = analysis["reviews"]
    ratings = [r["rating"] for r in reviews if r["rating"] is not None]
    mentions = Counter()
    for d in analysis["dimensions"]:
        mentions.update(d["distribution"])
    total_mentions = sum(mentions.values())

    def top(sentiment: str) -> list[dict]:
        ranked = sorted(analysis["dimensions"], key=lambda d: -d["distribution"][sentiment])
        return [{"name": d["name"], "count": d["distribution"][sentiment], "review_count": d["review_count"]}
                for d in ranked[:3] if d["distribution"][sentiment]]

    gyms = Counter(r["gym_name"] for r in reviews if r["gym_name"])
    failures = analysis["failures"]
    return {
        "gym_name": gyms.most_common(1)[0][0] if gyms else None,
        "total_reviews": len(reviews),
        "reviews_with_text": sum(r["has_text"] for r in reviews),
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "rating_distribution": [{"rating": n, "count": ratings.count(n)} for n in range(1, 6)],
        "sentiment": {
            s: {"count": mentions[s],
                "percent": round(100 * mentions[s] / total_mentions, 1) if total_mentions else 0.0}
            for s in SENTIMENTS
        },
        "total_mentions": total_mentions,
        "most_appreciated": top("positive"),
        "most_criticized": top("negative"),
        "generated_at": analysis["generated_at"],
        "model": analysis["model"],
        "stale": current_processed_at is not None and current_processed_at != analysis["source_processed_at"],
        "failed_reviews": len(set(failures["classification"]) | set(failures["sentiment"])),
        "failed_summaries": sorted(failures["summaries"]),
    }


def dimensions(analysis: dict) -> list[dict]:
    out = []
    for d in analysis["dimensions"]:
        examples = []
        for sentiment in SENTIMENTS:
            matching = [
                {"review_id": r["review_id"], "rating": r["rating"], "sentiment": sentiment, "evidence": m["evidence"]}
                for r in analysis["reviews"] for m in r["dimensions"]
                if m["name"] == d["name"] and m["sentiment"] == sentiment
            ]
            examples += matching[:3]
        out.append({**d, "examples": examples})
    return out


def search_reviews(
    analysis: dict, *, page: int, page_size: int, search: str | None = None, rating: int | None = None,
    sentiment: str | None = None, dimension: str | None = None, review_ids: list[str] | None = None,
) -> dict:
    needle = search.casefold().strip() if search else ""
    wanted = set(review_ids) if review_ids else None

    def matches(r: dict) -> bool:
        if wanted is not None and r["review_id"] not in wanted:
            return False
        if rating is not None and r["rating"] != rating:
            return False
        if needle and needle not in f"{r['original_review'] or ''}\n{r['reviewer_name'] or ''}".casefold():
            return False
        if sentiment or dimension:
            # Both filters must hold for the same mention: "negative" + "Pricing" means negative about pricing.
            return any((not sentiment or m["sentiment"] == sentiment) and
                       (not dimension or m["name"] == dimension) for m in r["dimensions"])
        return True

    found = [r for r in analysis["reviews"] if matches(r)]
    start = (page - 1) * page_size
    return {"items": found[start:start + page_size], "total": len(found), "page": page,
            "page_size": page_size, "total_pages": ceil(len(found) / page_size)}
