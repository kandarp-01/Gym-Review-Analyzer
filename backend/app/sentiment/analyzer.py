"""Phase 3: sentiment per (review, dimension)."""

import json
from collections.abc import Callable

from app.classification.classifier import MAX_CHARS
from app.config import Settings
from app.llm.batching import Cache, grounded, run_batched
from app.llm.service import StructuredLLM
from app.schemas.analysis import SentimentResponse
from app.sentiment.prompts import SYSTEM, VERSION


def analyze_sentiment(
    texts: dict[str, str], classified: dict[str, list[dict]], llm: StructuredLLM, cache: Cache,
    settings: Settings, progress: Callable[[int, int], None],
) -> tuple[dict[str, list[dict]], dict[str, str]]:
    items = {rid: {"text": texts[rid], "dimensions": dims} for rid, dims in classified.items() if dims}

    batch_number = 0
    def call(batch: dict[str, dict]) -> dict[str, list[dict]]:
        nonlocal batch_number
        batch_number += 1
        ids = list(batch)
        payload = [
            {"id": n, "text": batch[rid]["text"][:MAX_CHARS],
             "dimensions": [d["name"] for d in batch[rid]["dimensions"]]}
            for n, rid in enumerate(ids)
        ]
        response = llm.generate(SentimentResponse, SYSTEM, json.dumps(payload, ensure_ascii=False), diagnostic={"stage": "sentiment_analysis", "batch_number": batch_number, "batch_size": len(batch)})
        answered = {}
        for result in response.results:
            if not 0 <= result.id < len(ids):
                continue
            rid = ids[result.id]
            by_name = {s.dimension: s for s in result.sentiments}
            requested = {d["name"]: d["evidence"] for d in batch[rid]["dimensions"]}
            if set(by_name) != set(requested):
                continue
            answered[rid] = [
                {"name": name, "sentiment": by_name[name].sentiment,
                 # The classification evidence is already verified, so it is a safe fallback.
                 "evidence": by_name[name].evidence
                 if grounded(by_name[name].evidence, batch[rid]["text"]) else fallback}
                for name, fallback in requested.items()
            ]
        return answered

    return run_batched(
        items, call, cache=cache, batch_size=settings.sentiment_batch_size, progress=progress,
        cache_key=lambda item: Cache.key(VERSION, llm.model, item),
    )
