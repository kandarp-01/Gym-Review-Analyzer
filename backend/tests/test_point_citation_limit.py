import json
from collections import Counter

import pytest
from pydantic import ValidationError

from app.llm.batching import Cache
from app.schemas.analysis import DimensionSummary, Point
from app.summarization.summarizer import summarize_dimension
from app.summarization import prompts
from app.exceptions import LLMResponseError
from app.summarization.summarizer import _generate


def test_point_accepts_exactly_fifteen_citations():
    point = Point(text="supported", review_ids=[f"R{i}" for i in range(15)])
    assert len(point.review_ids) == 15


def test_point_rejects_sixteen_citations():
    with pytest.raises(ValidationError):
        Point(text="supported", review_ids=[f"R{i}" for i in range(16)])


def test_point_json_schema_emits_max_items_15():
    schema = Point.model_json_schema()
    assert schema["properties"]["review_ids"]["maxItems"] == 15


def test_dimension_summary_preserves_structure_and_filters_then_deduplicates_ids(tmp_path):
    class LLM:
        model = "test"
        usage = Counter()

        def generate(self, schema, system, user, *, diagnostic=None):
            assert schema is DimensionSummary
            return schema.model_validate({
                "summary": "ok",
                "appreciated": [{"text": "valid", "review_ids": ["R1", "R1", "R2", "R999"]}],
                "complaints": [], "observations": [], "patterns": [],
            })

    result = summarize_dimension("Equipment and Infrastructure", [
        {"id": "R1", "sentiment": "positive", "evidence": "one"},
        {"id": "R2", "sentiment": "positive", "evidence": "two"},
    ], LLM(), Cache(tmp_path / "cache.sqlite"), batch_size=10)

    assert list(result.model_dump()) == ["summary", "appreciated", "complaints", "observations", "patterns"]
    assert result.appreciated[0].review_ids == ["R1", "R2"]


@pytest.mark.parametrize("ids", [
    [f"R{i}" for i in range(18)],
    ["R1", "R1", "R2"],
    ["R1", "R999"],
    ["R1", "R999"] + [f"R{i}" for i in range(2, 18)],
])
def test_legacy_cached_citations_are_sanitized_before_schema_validation(tmp_path, ids):
    from app.llm.batching import Cache
    cache = Cache(tmp_path / "cache.sqlite")
    payload = {"dimension": "Equipment", "data": [{"id": "R1"}]}
    key = Cache.key(prompts.VERSION, "test", "DimensionSummary", prompts.BATCH,
                    json.dumps(payload, ensure_ascii=False))
    cache.put(key, {"summary": "preserve", "appreciated": [{"text": "Point", "review_ids": ids}],
                    "complaints": [{"text": "   ", "review_ids": ["R1"]},
                                   {"text": "Uncited", "review_ids": ["R999"]}],
                    "observations": [], "patterns": []})
    class NoCall:
        model = "test"
        def generate(self, *args, **kwargs): raise AssertionError("cache should be used")
    result = _generate(DimensionSummary, prompts.BATCH, payload, {"R1"}, NoCall(), cache)
    assert result.summary == "preserve"
    assert result.appreciated[0].review_ids == ["R1"]
    assert result.complaints == []


def test_legacy_cached_summary_empty_after_filter_fails(tmp_path):
    cache = Cache(tmp_path / "cache.sqlite")
    payload = {"dimension": "Equipment", "data": [{"id": "R1"}]}
    key = Cache.key(prompts.VERSION, "test", "DimensionSummary", prompts.BATCH,
                    json.dumps(payload, ensure_ascii=False))
    cache.put(key, {"summary": "old", "appreciated": [{"text": "unsupported", "review_ids": ["R999"]}],
                    "complaints": [], "observations": [], "patterns": []})
    class NoCall:
        model = "test"
        def generate(self, *args, **kwargs): raise AssertionError("cache should be used")
    with pytest.raises(LLMResponseError, match="no usable"):
        _generate(DimensionSummary, prompts.BATCH, payload, {"R1"}, NoCall(), cache)
