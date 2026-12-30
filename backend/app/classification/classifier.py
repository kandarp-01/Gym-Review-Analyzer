
"""Phase 2: multi-label dimension classification with evidence grounded in review text."""

import json
from collections.abc import Callable

from app.classification.prompts import SYSTEM, VERSION
from app.config import Settings
from app.llm.batching import Cache, grounded, run_batched
from app.llm.service import StructuredLLM
from app.schemas.analysis import ClassificationResponse, DIMENSIONS

MAX_CHARS = 6000


def classify(
    texts: dict[str, str],
    llm: StructuredLLM,
    cache: Cache,
    settings: Settings,
    progress: Callable[[int, int], None],
) -> tuple[dict[str, list[dict]], dict[str, str]]:

    batch_number = 0
    valid_dimensions = set(DIMENSIONS)

    def call(batch: dict[str, str]) -> dict[str, list[dict]]:
        nonlocal batch_number
        batch_number += 1

        ids = list(batch)

        # Keep the exact text supplied to the LLM.
        review_texts = {
            rid: batch[rid][:MAX_CHARS]
            for rid in ids
        }

        # Create batch-local integer IDs.
        payload = [
            {
                "id": index,
                "text": review_texts[rid],
            }
            for index, rid in enumerate(ids)
        ]

        response = llm.generate(
            ClassificationResponse,
            SYSTEM,
            json.dumps(payload, ensure_ascii=False),
            diagnostic={
                "stage": "dimension_classification",
                "batch_number": batch_number,
                "batch_size": len(batch),
            },
        )

        # Initialize every review to an empty classification.
        answered = {
            rid: []
            for rid in ids
        }

        seen_result_ids = set()

        for result in response.results:

            # Validate batch-local review ID.
            if not 0 <= result.id < len(ids):
                continue

            # Prevent duplicate classification results for one review.
            if result.id in seen_result_ids:
                continue

            seen_result_ids.add(result.id)

            rid = ids[result.id]
            original_text = review_texts[rid]

            matches = {}

            for match in result.dimensions:

                # Validate dimension name.
                if match.name not in valid_dimensions:
                    continue

                # Validate exact evidence against supplied review text.
                if not grounded(match.evidence, original_text):
                    continue

                # Keep each dimension only once.
                matches.setdefault(
                    match.name,
                    {
                        "name": match.name,
                        "relevance": True,
                        "evidence": match.evidence,
                    },
                )

            answered[rid] = list(matches.values())

        return answered

    return run_batched(
        texts,
        call,
        cache=cache,
        batch_size=settings.classification_batch_size,
        progress=progress,
        cache_key=lambda text: Cache.key(
            VERSION,
            llm.model,
            text,
        ),
    )
