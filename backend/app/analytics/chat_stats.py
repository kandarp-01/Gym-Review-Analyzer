"""Python-computed numbers for chat answers. The LLM never calculates any of these.

`rating` on an analysis.json review is that customer's own stars: the preprocessing step maps the
source `review_rating` column to it. The gym-wide average in the source is not carried over.
"""
from collections import Counter

from app.schemas.analysis import SENTIMENTS

MIN_MENTIONS = 5  # fewer than this and a dimension is reported as thin data
MIN_PERIOD_REVIEWS = 5


def unique_reviews(analysis: dict) -> list[dict]:
    seen, out = set(), []
    for review in analysis.get("reviews") or []:
        rid = review.get("review_id")
        if rid and rid not in seen:
            seen.add(rid)
            out.append(review)
    return out


def in_period(analysis: dict, start: str | None = None, end: str | None = None) -> dict:
    """Return an analysis-shaped snapshot restricted to dated review months."""
    reviews = []
    for review in unique_reviews(analysis):
        date = review.get("review_date")
        month = date[:7] if isinstance(date, str) else ""
        if (start or end) and (len(month) != 7 or month[4:5] != "-"):
            continue
        if (start and month < start) or (end and month > end):
            continue
        reviews.append(review)
    names = list(dict.fromkeys(d.get("name") for d in analysis.get("dimensions") or []))
    dimensions = []
    for name in names:
        mentions = [m for r in reviews for m in r.get("dimensions") or [] if m.get("name") == name]
        dimensions.append({"name": name, "review_count": len(mentions), "summary": None,
                           "distribution": {s: sum(m.get("sentiment") == s for m in mentions) for s in SENTIMENTS}})
    return {**analysis, "reviews": reviews, "dimensions": dimensions}


def percent(part: int, whole: int) -> float:
    return round(part * 100 / whole, 1) if whole else 0.0


def dimension_stats(dimension: dict) -> dict:
    counts = {s: int((dimension.get("distribution") or {}).get(s, 0)) for s in SENTIMENTS}
    total = sum(counts.values())
    return {"dimension": dimension["name"], "total_mentions": total, "sentiment_counts": counts,
            "positive_percent": percent(counts["positive"], total),
            "negative_percent": percent(counts["negative"], total),
            "limited_data": total < MIN_MENTIONS}


def overall_stats(analysis: dict) -> dict:
    mentions = Counter()
    for dimension in analysis.get("dimensions") or []:
        mentions.update(dimension_stats(dimension)["sentiment_counts"])
    total = sum(mentions.values())
    return {"total_reviews": len(unique_reviews(analysis)), "total_mentions": total,
            "sentiment_counts": {s: mentions[s] for s in SENTIMENTS},
            "positive_percent": percent(mentions["positive"], total),
            "negative_percent": percent(mentions["negative"], total)}


def rating_stats(analysis: dict) -> dict:
    reviews = unique_reviews(analysis)
    ratings = [r["rating"] for r in reviews if isinstance(r.get("rating"), (int, float))]
    return {"total_reviews": len(reviews), "rated_reviews": len(ratings),
            "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "rating_distribution": {str(n): ratings.count(n) for n in range(1, 6)}}


def ranking(analysis: dict, sentiment: str = "negative") -> list[dict]:
    """Dimensions with enough data, highest share of the sentiment first."""
    rows = [dimension_stats(d) for d in analysis.get("dimensions") or []]
    rows = [r for r in rows if not r["limited_data"] and r["sentiment_counts"][sentiment]]
    return sorted(rows, key=lambda r: (-r[f"{sentiment}_percent"], -r["sentiment_counts"][sentiment]))


def trend(analysis: dict, dimension: str | None = None, *, quarterly: bool = False,
          start: str | None = None, end: str | None = None) -> list[dict]:
    """Per-period figures, only for periods with enough reviews to mean something."""
    buckets: dict[str, list[dict]] = {}
    for review in unique_reviews(analysis):
        date = review.get("review_date")
        if not isinstance(date, str) or len(date) < 7 or not date[5:7].isdigit():
            continue
        month = date[:7]
        if (start and month < start) or (end and month > end):
            continue
        key = f"{date[:4]}-Q{(int(date[5:7]) - 1) // 3 + 1}" if quarterly else date[:7]
        buckets.setdefault(key, []).append(review)
    periods = []
    for key in sorted(buckets):
        reviews = buckets[key]
        mentions = [m for r in reviews for m in r.get("dimensions") or []
                    if not dimension or m.get("name") == dimension]
        relevant = [r for r in reviews if not dimension
                    or any(m.get("name") == dimension for m in r.get("dimensions") or [])]
        if len(relevant) < MIN_PERIOD_REVIEWS or not mentions:
            continue
        ratings = [r["rating"] for r in relevant if isinstance(r.get("rating"), (int, float))]
        periods.append({"period": key, "review_count": len(relevant),
                        "positive_percent": percent(sum(m.get("sentiment") == "positive" for m in mentions), len(mentions)),
                        "negative_percent": percent(sum(m.get("sentiment") == "negative" for m in mentions), len(mentions)),
                        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None})
    return periods
