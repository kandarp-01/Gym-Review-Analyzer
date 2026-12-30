
"""Phases 4 and 5: hierarchical dimension summaries and the overall report.

The model sees short aliases (R1, R2...) instead of review IDs.
Citations are validated against the aliases available in the current
LLM input, and points without valid citations are dropped.
"""

import json
import logging
import re
from typing import TypeVar

from pydantic import BaseModel

from app.llm.batching import Cache
from app.exceptions import LLMResponseError
from app.llm.service import StructuredLLM
from app.schemas.analysis import DimensionSummary, OverallReport
from app.summarization import prompts


T = TypeVar("T", DimensionSummary, OverallReport)

MERGE_FAN_IN = 6
MAX_CITATIONS = 15

logger = logging.getLogger(__name__)


def _points(model: BaseModel) -> list[str]:
    """Return list-valued point categories."""
    return [
        name
        for name, value in model
        if isinstance(value, list)
    ]


def _citation_ids(summary: DimensionSummary) -> set[str]:
    """Extract citations available in a dimension summary."""
    allowed = set()

    for category in _points(summary):
        for point in getattr(summary, category):
            allowed.update(point.review_ids)

    return allowed


def _diagnose_duplicate_points(
    partials: list[DimensionSummary],
) -> dict[str, int]:
    """Log exact normalized-text duplicates without exposing text or citation IDs."""

    groups: dict[str, list[dict]] = {}
    total_points = 0

    for partial_index, partial in enumerate(partials, start=1):
        for category in _points(partial):
            for point_index, point in enumerate(
                getattr(partial, category), start=1
            ):
                total_points += 1

                normalized = re.sub(
                    r"\s+", " ", point.text
                ).strip().casefold()

                if normalized:
                    groups.setdefault(normalized, []).append({
                        "location": f"P{partial_index}.{category}[{point_index}]",
                        "category": category,
                        "citation_ids": set(point.review_ids),
                        "serialized_chars": len(
                            json.dumps(
                                point.model_dump(),
                                ensure_ascii=False,
                            )
                        ),
                    })

    duplicates = [
        items for items in groups.values()
        if len(items) > 1
    ]

    within_category = sum(
        any(
            sum(
                item["category"] == category
                for item in items
            ) > 1
            for category in {
                item["category"] for item in items
            }
        )
        for items in duplicates
    )

    across_categories = sum(
        len({item["category"] for item in items}) > 1
        for items in duplicates
    )

    identical_sets = sum(
        all(
            item["citation_ids"] == items[0]["citation_ids"]
            for item in items[1:]
        )
        for items in duplicates
    )

    different_sets = len(duplicates) - identical_sets

    duplicate_occurrences = sum(
        len(items) - 1
        for items in duplicates
    )

    duplicate_chars = sum(
        item["serialized_chars"]
        for items in duplicates
        for item in items[1:]
    )

    for items in duplicates:
        intersection = set.intersection(
            *(item["citation_ids"] for item in items)
        )

        union = set.union(
            *(item["citation_ids"] for item in items)
        )

        logger.info(
            "merge_duplicate_group point_count=%d categories=%s "
            "locations=%s citation_counts=%s "
            "citation_intersection_count=%d "
            "citation_union_count=%d citation_sets_identical=%s",
            len(items),
            sorted({item["category"] for item in items}),
            [item["location"] for item in items],
            [len(item["citation_ids"]) for item in items],
            len(intersection),
            len(union),
            all(
                item["citation_ids"] == items[0]["citation_ids"]
                for item in items[1:]
            ),
        )

    metrics = {
        "total_input_points": total_points,
        "exact_duplicate_groups": len(duplicates),
        "duplicate_point_occurrences": duplicate_occurrences,
        "duplicate_groups_within_same_category": within_category,
        "duplicate_groups_across_categories": across_categories,
        "duplicate_groups_with_identical_citation_sets": identical_sets,
        "duplicate_groups_with_different_citation_sets": different_sets,
        "duplicate_serialized_chars_estimate": duplicate_chars,
    }

    logger.info(
        "merge_duplicate_metrics %s character_measurement=true",
        metrics,
    )

    return metrics


def _sanitize_cached_points(
    cached: dict,
    allowed: set[str],
) -> dict:
    """Sanitize legacy cached citation lists before schema validation."""

    cleaned = dict(cached)

    for category, value in cleaned.items():
        if not isinstance(value, list):
            continue

        sanitized = []

        for raw_point in value:
            if (
                isinstance(raw_point, dict)
                and isinstance(raw_point.get("review_ids"), list)
            ):
                raw_point = dict(raw_point)

                raw_point["review_ids"] = list(
                    dict.fromkeys(
                        rid
                        for rid in raw_point["review_ids"]
                        if isinstance(rid, str)
                        and rid in allowed
                    )
                )[:MAX_CITATIONS]

            sanitized.append(raw_point)

        cleaned[category] = sanitized

    return cleaned


def _generate(
    schema: type[T],
    system: str,
    data: object,
    allowed: set[str],
    llm: StructuredLLM,
    cache: Cache,
    *,
    summary_type: str | None = None,
) -> T:
    """Generate, validate, sanitize, and cache a grounded summary."""

    user = json.dumps(data, ensure_ascii=False)

    key = Cache.key(
        prompts.VERSION,
        llm.model,
        schema.__name__,
        system,
        user,
    )

    hit = cache.get(key)

    if hit is not None:

        if isinstance(hit, dict):
            hit = _sanitize_cached_points(hit, allowed)

        result = schema.model_validate(hit)

    elif summary_type:

        result = llm.generate(
            schema,
            system,
            user,
            diagnostic={
                "summary_type": summary_type,
            },
        )

    else:

        result = llm.generate(
            schema,
            system,
            user,
        )

    # Validate every generated point and its citations.
    for field in _points(result):

        kept = []

        for point in getattr(result, field):

            valid_ids = list(
                dict.fromkeys(
                    rid
                    for rid in point.review_ids
                    if isinstance(rid, str)
                    and rid in allowed
                )
            )[:MAX_CITATIONS]

            point.review_ids = valid_ids

            # Keep only meaningful points with valid citations.
            if valid_ids and point.text.strip():
                kept.append(point)

        setattr(result, field, kept)

    # A dimension summary must contain at least one usable cited point.
    if (
        schema is DimensionSummary
        and isinstance(data, dict)
        and data.get("data")
        and not any(
            getattr(result, field)
            for field in _points(result)
        )
    ):
        raise LLMResponseError(
            "Dimension summary contained no usable cited points "
            "after validation."
        )

    cache.put(
        key,
        result.model_dump(),
    )

    return result


def summarize_dimension(
    name: str,
    excerpts: list[dict],
    llm: StructuredLLM,
    cache: Cache,
    batch_size: int,
) -> DimensionSummary:
    """Generate hierarchical summaries for one gym dimension.

    excerpts:
        [
            {
                "id": "R1",
                "sentiment": "positive",
                "evidence": "The trainers are very helpful."
            }
        ]
    """

    if not excerpts:
        raise ValueError(
            "Cannot summarize a dimension without review excerpts."
        )

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero.")

    # Initial batch summarization.
    level = []

    for start in range(0, len(excerpts), batch_size):

        batch = excerpts[start:start + batch_size]

        # IMPORTANT: Only allow IDs actually supplied in this batch.
        batch_allowed = {
            excerpt["id"]
            for excerpt in batch
        }

        data = {
            "dimension": name,
            "data": batch,
        }

        summary = _generate(
            DimensionSummary,
            prompts.BATCH,
            data,
            batch_allowed,
            llm,
            cache,
            summary_type="initial_batch",
        )

        level.append(summary)

    # Hierarchical merge.
    merge_level = 1

    while len(level) > 1:

        groups = [
            level[i:i + MERGE_FAN_IN]
            for i in range(0, len(level), MERGE_FAN_IN)
        ]

        merged = []

        for group in groups:

            if len(group) == 1:
                merged.append(group[0])
                continue

            data = {
                "dimension": name,
                "data": [
                    summary.model_dump()
                    for summary in group
                ],
            }

            serialized = json.dumps(
                data,
                ensure_ascii=False,
            )

            _diagnose_duplicate_points(group)

            # IMPORTANT: Merge can only cite IDs present in its inputs.
            merge_allowed = set().union(
                *(_citation_ids(summary) for summary in group)
            )

            logger.info(
                "dimension_merge_input "
                "merge_level=%d "
                "merge_input_count=%d "
                "merge_input_chars=%d "
                "merge_input_tokens_est=%d "
                "merge_fan_in=%d "
                "partial_summary_chars=%s "
                "citation_count=%d",
                merge_level,
                len(group),
                len(serialized),
                (len(serialized) + 3) // 4,
                MERGE_FAN_IN,
                [
                    len(
                        json.dumps(
                            summary.model_dump(),
                            ensure_ascii=False,
                        )
                    )
                    for summary in group
                ],
                len(merge_allowed),
            )

            merged_summary = _generate(
                DimensionSummary,
                prompts.MERGE,
                data,
                merge_allowed,
                llm,
                cache,
                summary_type="merge",
            )

            merged.append(merged_summary)

        level = merged
        merge_level += 1

    return level[0]


def summarize_overall(
    dimensions: list[dict],
    llm: StructuredLLM,
    cache: Cache,
) -> OverallReport:
    """Generate the overall gym report from dimension summaries."""

    allowed = {
        review_id
        for dimension in dimensions
        for field in (
            "appreciated",
            "complaints",
            "observations",
            "patterns",
        )
        for point in dimension["summary"][field]
        for review_id in point["review_ids"]
    }

    return _generate(
        OverallReport,
        prompts.OVERALL,
        dimensions,
        allowed,
        llm,
        cache,
        summary_type="overall_report",
    )
