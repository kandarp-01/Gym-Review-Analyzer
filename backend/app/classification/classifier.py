"""Phase 2: multi-label dimension classification with evidence grounded in the review text."""

import json
from collections.abc import Callable

from app.classification.prompts import SYSTEM, VERSION
from app.config import Settings
from app.llm.batching import Cache, grounded, run_batched
from app.llm.service import StructuredLLM
from app.schemas.analysis import ClassificationResponse

MAX_CHARS = 6000


def classify(
    texts: dict[str, str], llm: StructuredLLM, cache: Cache, settings: Settings,
    progress: Callable[[int, int], None],
) -> tuple[dict[str, list[dict]], dict[str, str]]:
    batch_number = 0
    def call(batch: dict[str, str]) -> dict[str, list[dict]]:
        nonlocal batch_number
        batch_number += 1
        ids = list(batch)
        payload = [{"id": n, "text": batch[rid][:MAX_CHARS]} for n, rid in enumerate(ids)]
        response = llm.generate(ClassificationResponse, SYSTEM, json.dumps(payload, ensure_ascii=False), diagnostic={"stage": "dimension_classification", "batch_number": batch_number, "batch_size": len(batch)})
        answered = {}
        for result in response.results:
            if not 0 <= result.id < len(ids):
                continue
            rid = ids[result.id]
            matches = {}
            for match in result.dimensions:
                if grounded(match.evidence, batch[rid]):
                    matches.setdefault(
                        match.name, {"name": match.name, "relevance": True, "evidence": match.evidence})
            # Labels were proposed but none could be backed by the text: treat as a bad answer.
            if result.dimensions and not matches:
                continue
            answered[rid] = list(matches.values())
        return answered

    return run_batched(
        texts, call, cache=cache, batch_size=settings.classification_batch_size, progress=progress,
        cache_key=lambda text: Cache.key(VERSION, llm.model, text),
    )
