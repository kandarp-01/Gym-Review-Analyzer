
"""Phase 3: sentiment per (review, dimension)."""

import json
from collections.abc import Callable

from app.classification.classifier import MAX_CHARS
from app.config import Settings
from app.llm.batching import Cache, grounded, run_batched
from app.llm.service import StructuredLLM
from app.schemas.analysis import SentimentResponse
from app.sentiment.prompts import SYSTEM, VERSION


VALID_SENTIMENTS = {
    "positive",
    "negative",
    "neutral",
    "mixed",
}


def analyze_sentiment(
    texts: dict[str, str],
    classified: dict[str, list[dict]],
    llm: StructuredLLM,
    cache: Cache,
    settings: Settings,
    progress: Callable[[int, int], None],
) -> tuple[dict[str, list[dict]], dict[str, str]]:

    # Only reviews containing classified dimensions require sentiment analysis.
    items = {
        rid: {
            "text": texts[rid],
            "dimensions": dims,
        }
        for rid, dims in classified.items()
        if dims and rid in texts
    }

    batch_number = 0

    def call(batch: dict[str, dict]) -> dict[str, list[dict]]:
        nonlocal batch_number
        batch_number += 1

        ids = list(batch)

        # Keep the exact text supplied to the LLM.
        review_texts = {
            rid: batch[rid]["text"][:MAX_CHARS]
            for rid in ids
        }

        payload = [
            {
                "id": index,
                "text": review_texts[rid],
                "dimensions": [
                    d["name"]
                    for d in batch[rid]["dimensions"]
                ],
            }
            for index, rid in enumerate(ids)
        ]

        response = llm.generate(
            SentimentResponse,
            SYSTEM,
            json.dumps(payload, ensure_ascii=False),
            diagnostic={
                "stage": "sentiment_analysis",
                "batch_number": batch_number,
                "batch_size": len(batch),
            },
        )

        answered = {}
        seen_result_ids = set()

        for result in response.results:

            # Validate batch-local ID.
            if not 0 <= result.id < len(ids):
                continue

            # Reject duplicate review results.
            if result.id in seen_result_ids:
                continue

            seen_result_ids.add(result.id)

            rid = ids[result.id]
            original_text = review_texts[rid]

            requested = {
                d["name"]: d["evidence"]
                for d in batch[rid]["dimensions"]
            }

            by_name = {
                s.dimension: s
                for s in result.sentiments
            }

            # Every requested dimension must have exactly one result.
            if (
                len(by_name) != len(result.sentiments)
                or set(by_name) != set(requested)
            ):
                continue

            sentiment_results = []

            valid_result = True

            for name, fallback in requested.items():

                sentiment_item = by_name[name]

                # Validate sentiment category.
                if sentiment_item.sentiment not in VALID_SENTIMENTS:
                    valid_result = False
                    break

                # Prefer LLM evidence when exactly grounded.
                # Otherwise use previously verified classification evidence.
                evidence = sentiment_item.evidence

                if not grounded(evidence, original_text):
                    evidence = fallback

                # Never return ungrounded evidence.
                if not grounded(evidence, original_text):
                    valid_result = False
                    break

                sentiment_results.append(
                    {
                        "name": name,
                        "sentiment": sentiment_item.sentiment,
                        "evidence": evidence,
                    }
                )

            if valid_result:
                answered[rid] = sentiment_results

        return answered

    return run_batched(
        items,
        call,
        cache=cache,
        batch_size=settings.sentiment_batch_size,
        progress=progress,
        cache_key=lambda item: Cache.key(
            VERSION,
            llm.model,
            item,
        ),
    )
