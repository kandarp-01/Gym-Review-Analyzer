from collections import Counter
import json

from app.llm.batching import Cache
from app.schemas.analysis import DimensionSummary
from app.summarization.summarizer import summarize_dimension


class RecordingLLM:
    model = "test"
    usage = Counter()

    def __init__(self):
        self.diagnostics = []

    def generate(self, schema, system, user, *, diagnostic=None):
        self.diagnostics.append(diagnostic)
        payload = json.loads(user)
        items = payload.get("data")
        if not isinstance(items, list) or not items:
            raise AssertionError("RecordingLLM requires nonempty test data")
        review_ids = []
        for item in items:
            if not isinstance(item, dict):
                raise AssertionError("RecordingLLM payload items must be objects")
            if isinstance(item.get("id"), str):
                review_ids.append(item["id"])
            for category in ("appreciated", "complaints", "observations", "patterns"):
                for point in item.get(category, []):
                    if isinstance(point, dict):
                        review_ids.extend(rid for rid in point.get("review_ids", []) if isinstance(rid, str))
        if not review_ids:
            raise AssertionError("RecordingLLM payload contains no usable citation IDs")
        return DimensionSummary(summary="", appreciated=(
            [{"text": "Supported test insight", "review_ids": [review_ids[0]]}]),
            complaints=[], observations=[], patterns=[])


def test_initial_and_merge_requests_have_distinct_summary_types(tmp_path):
    llm = RecordingLLM()
    excerpts = [{"id": f"R{i}", "sentiment": "positive", "evidence": "good"} for i in range(7)]

    summarize_dimension("Equipment and Infrastructure", excerpts, llm, Cache(tmp_path / "cache.sqlite"), 1)

    assert [d["summary_type"] for d in llm.diagnostics] == ["initial_batch"] * 7 + ["merge"] * 2
