"""Phases 2-6 backend, with a scripted LLM. No network."""

import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.classification.classifier import classify
from app.exceptions import LLMFatalError, LLMResponseError
from app.llm.batching import Cache
from app.llm.service import OllamaLLM
from app.main import create_app
from app.preprocessing.preprocessing_pipeline import run_pipeline
from app.schemas import analysis as s
from app.sentiment.analyzer import analyze_sentiment
from app.services.analysis_service import run_analysis
from app.summarization.summarizer import summarize_dimension, summarize_overall
from tests.conftest import make_row

EQUIP, STAFF, CROWD = "Equipment and Infrastructure", "Trainers and Staff Behaviour", "Crowd and Waiting Time"
REVIEW = "The trainers are excellent, but the gym is overcrowded and the machines are old."
EVIDENCE = {
    STAFF: ("The trainers are excellent", "positive"),
    CROWD: ("the gym is overcrowded", "negative"),
    EQUIP: ("the machines are old", "negative"),
}


class FakeLLM:
    model = "fake"

    def __init__(self, override=None):
        self.usage, self.calls, self.override = Counter(), [], override

    def generate(self, schema, system, user, *, diagnostic=None):
        self.calls.append((schema, json.loads(user)))
        if self.override:
            out = self.override(schema, json.loads(user))
            if out is not None:
                return schema.model_validate(out)
        data = json.loads(user)
        if schema is s.ClassificationResponse:
            out = {"results": [{"id": r["id"], "dimensions": [
                {"name": n, "evidence": e} for n, (e, _) in EVIDENCE.items() if e in r["text"]]} for r in data]}
        elif schema is s.SentimentResponse:
            out = {"results": [{"id": r["id"], "sentiments": [
                {"dimension": n, "sentiment": EVIDENCE[n][1], "evidence": EVIDENCE[n][0]}
                for n in r["dimensions"]]} for r in data]}
        elif schema is s.DimensionSummary:
            out = {"summary": "ok", "appreciated": [{"text": "cited", "review_ids": ["R1", "R999"]},
                                                    {"text": "invented", "review_ids": ["R999"]}],
                   "complaints": [], "observations": [], "patterns": []}
        else:
            out = {"perception": "ok", "strengths": [{"text": "cited", "review_ids": ["R1"]}], "weaknesses": [],
                   "frequent_complaints": [], "improvement_areas": [], "satisfaction_patterns": [],
                   "recommendations": [{"text": "generic advice", "review_ids": []}]}
        return schema.model_validate(out)


@pytest.fixture
def cache(tmp_path):
    return Cache(tmp_path / "cache.sqlite3")


def quiet(*_):
    pass


# --- Phase 2

def test_multi_label_with_evidence(settings, cache):
    results, failures = classify({"a": REVIEW}, FakeLLM(), cache, settings, quiet)
    assert not failures
    assert {d["name"] for d in results["a"]} == {STAFF, CROWD, EQUIP}


def test_review_with_no_dimension_is_valid(settings, cache):
    assert classify({"a": "ok"}, FakeLLM(), cache, settings, quiet) == ({"a": []}, {})


def test_hallucinated_evidence_is_dropped(settings, cache):
    def answer(schema, data):
        return {"results": [{"id": 0, "dimensions": [
            {"name": EQUIP, "evidence": "the machines are old"},
            {"name": "Cleanliness and Hygiene", "evidence": "showers are filthy"}]}]}
    results, _ = classify({"a": REVIEW}, FakeLLM(answer), cache, settings, quiet)
    assert [d["name"] for d in results["a"]] == [EQUIP]


def test_only_hallucinated_evidence_is_a_tracked_failure(settings, cache):
    def answer(schema, data):
        return {"results": [{"id": 0, "dimensions": [{"name": EQUIP, "evidence": "brand new sauna"}]}]}
    results, failures = classify({"a": REVIEW}, FakeLLM(answer), cache, settings, quiet)
    assert not results and "a" in failures


def test_unknown_dimension_fails_schema():
    with pytest.raises(ValidationError):
        s.DimensionMatch(name="Parking", evidence="x")


def test_one_bad_review_does_not_sink_its_batch(settings, cache):
    def answer(schema, data):
        if any("poison" in r["text"] for r in data):
            raise LLMResponseError("malformed")
    texts = {f"r{i}": f"{REVIEW} {i}" for i in range(7)} | {"bad": "poison"}
    results, failures = classify(texts, FakeLLM(answer), cache, settings, quiet)
    assert set(failures) == {"bad"} and len(results) == 7


def test_batches_respect_batch_size(settings, cache):
    llm = FakeLLM()
    classify({f"r{i}": f"{REVIEW} {i}" for i in range(23)}, llm, cache, settings, quiet)
    assert [len(d) for _, d in llm.calls] == [10, 10, 3]


def test_cached_reviews_are_not_sent_again(settings, cache):
    classify({"a": REVIEW}, FakeLLM(), cache, settings, quiet)
    llm = FakeLLM()
    classify({"a": REVIEW}, llm, cache, settings, quiet)
    assert not llm.calls


def test_fatal_error_stops_but_keeps_finished_batches(settings, cache):
    seen = []
    def answer(schema, data):
        seen.append(1)
        if len(seen) == 2:
            raise LLMFatalError("rate limited")
    texts = {f"r{i}": f"{REVIEW} {i}" for i in range(15)}
    with pytest.raises(LLMFatalError):
        classify(texts, FakeLLM(answer), cache, settings, quiet)
    llm = FakeLLM()
    classify(texts, llm, cache, settings, quiet)
    assert [len(d) for _, d in llm.calls] == [5]


# --- Phase 3

def _classified():
    return {"a": [{"name": n, "evidence": e} for n, (e, _) in EVIDENCE.items()]}


def test_sentiment_differs_per_dimension(settings, cache):
    results, _ = analyze_sentiment({"a": REVIEW}, _classified(), FakeLLM(), cache, settings, quiet)
    assert {d["name"]: d["sentiment"] for d in results["a"]} == {STAFF: "positive", CROWD: "negative", EQUIP: "negative"}


def test_missing_dimension_in_answer_is_a_failure(settings, cache):
    def answer(schema, data):
        return {"results": [{"id": 0, "sentiments": [
            {"dimension": STAFF, "sentiment": "positive", "evidence": "The trainers are excellent"}]}]}
    results, failures = analyze_sentiment({"a": REVIEW}, _classified(), FakeLLM(answer), cache, settings, quiet)
    assert not results and "a" in failures


def test_ungrounded_sentiment_evidence_falls_back(settings, cache):
    def answer(schema, data):
        return {"results": [{"id": 0, "sentiments": [
            {"dimension": n, "sentiment": "neutral", "evidence": "made up"} for n in EVIDENCE]}]}
    results, _ = analyze_sentiment({"a": REVIEW}, _classified(), FakeLLM(answer), cache, settings, quiet)
    assert {d["evidence"] for d in results["a"]} == {e for e, _ in EVIDENCE.values()}


def test_invalid_sentiment_label_fails_schema():
    with pytest.raises(ValidationError):
        s.DimensionSentiment(dimension=EQUIP, sentiment="angry", evidence="x")


# --- Phases 4 and 5

def _excerpts(n):
    return [{"id": f"R{i}", "sentiment": "positive", "evidence": "good"} for i in range(1, n + 1)]


@pytest.mark.parametrize("reviews,calls", [(5, 1), (40, 1), (41, 3), (280, 9)])
def test_hierarchical_summarization(cache, reviews, calls):
    llm = FakeLLM()
    summarize_dimension(EQUIP, _excerpts(reviews), llm, cache, batch_size=40)
    # 7 batches: 7 summaries, one merge of the first six (the seventh carries over), one final merge.
    assert len(llm.calls) == calls


def test_invented_citations_are_removed(cache):
    summary = summarize_dimension(EQUIP, _excerpts(3), FakeLLM(), cache, batch_size=40)
    assert [(p.text, p.review_ids) for p in summary.appreciated] == [("cited", ["R1"])]


def test_uncited_recommendations_are_removed(cache):
    summary = summarize_dimension(EQUIP, _excerpts(3), FakeLLM(), cache, batch_size=40)
    report = summarize_overall([{"name": EQUIP, "summary": summary.model_dump()}], FakeLLM(), cache)
    assert report.recommendations == [] and len(report.strengths) == 1


# --- End to end + Phase 6 API

@pytest.fixture
def client(settings, write_csv):
    write_csv([
        make_row(review_id="real-1", review_text=REVIEW, review_rating="3"),
        make_row(review_id="real-2", review_text="", review_rating="5"),
        make_row(review_id="real-3", review_text="The trainers are excellent", review_rating="4", author_title="Ravi"),
    ])
    run_pipeline(settings)
    app = create_app(settings)
    app.state.analysis.llm_factory = lambda _: FakeLLM()
    return TestClient(app)


@pytest.fixture
def analyzed(client):
    assert client.post("/api/analysis/run").status_code == 202
    assert client.get("/api/analysis/status").json()["state"] == "completed"
    return client


@pytest.mark.parametrize("path", ["overview", "dimensions", "report", "reviews"])
def test_404_before_analysis(client, path):
    assert client.get(f"/api/analytics/{path}").status_code == 404


def test_ollama_configuration_is_default_provider(settings):
    app = create_app(settings)
    assert app.state.analysis.llm_factory is OllamaLLM


def test_overview(analyzed):
    data = analyzed.get("/api/analytics/overview").json()
    assert (data["total_reviews"], data["reviews_with_text"], data["average_rating"]) == (3, 2, 4.0)
    assert data["sentiment"]["positive"] == {"count": 2, "percent": 50.0}
    assert data["most_appreciated"][0]["name"] == STAFF
    assert not data["stale"]


def test_overview_flags_stale_results(analyzed, settings):
    run_pipeline(settings)
    assert analyzed.get("/api/analytics/overview").json()["stale"]


def test_dimensions(analyzed):
    data = {d["name"]: d for d in analyzed.get("/api/analytics/dimensions").json()}
    assert len(data) == 10
    assert data[STAFF]["review_count"] == 2 and len(data[STAFF]["examples"]) == 2
    assert data["Pricing and Membership"]["summary"] is None


def test_citations_are_real_review_ids(analyzed):
    report = analyzed.get("/api/analytics/report").json()["report"]
    assert report["strengths"][0]["review_ids"] == ["real-1"]


@pytest.mark.parametrize("params,ids", [
    ({}, ["real-1", "real-2", "real-3"]),
    ({"rating": 5}, ["real-2"]),
    ({"search": "OVERCROWDED"}, ["real-1"]),
    ({"search": "ravi"}, ["real-3"]),
    ({"sentiment": "negative"}, ["real-1"]),
    ({"dimension": STAFF}, ["real-1", "real-3"]),
    ({"dimension": STAFF, "sentiment": "negative"}, []),
    ({"review_id": ["real-2", "real-3"]}, ["real-2", "real-3"]),
])
def test_review_filters(analyzed, params, ids):
    items = analyzed.get("/api/analytics/reviews", params=params).json()["items"]
    assert [r["review_id"] for r in items] == ids


def test_review_images_are_additive_and_exposed_by_analytics_api(analyzed):
    item = analyzed.get("/api/analytics/reviews").json()["items"][0]
    assert "review_img_urls" in item and "review_img_url" in item
    assert item["review_img_urls"] == "" and item["review_img_url"] == ""


def test_existing_analysis_is_enriched_from_cleaned_records_without_changing_paging(analyzed, settings):
    path = settings.processed_dir / "cleaned_reviews.json"
    records = json.loads(path.read_text())
    records[0]["source"]["review_img_urls"] = ["https://example.test/a.jpg", "https://example.test/b.jpg"]
    records[0]["source"]["review_img_url"] = None
    path.write_text(json.dumps(records))
    page = analyzed.get("/api/analytics/reviews", params={"page": 1, "page_size": 1}).json()
    item = page["items"][0]
    assert item["review_img_urls"] == ["https://example.test/a.jpg", "https://example.test/b.jpg"]
    assert item["review_img_url"] is None
    assert (page["total"], page["page"], page["page_size"], page["total_pages"]) == (3, 1, 1, 3)


def test_missing_or_malformed_cleaned_records_do_not_break_analytics(analyzed, settings):
    path = settings.processed_dir / "cleaned_reviews.json"
    original = path.read_bytes()
    path.unlink()
    assert analyzed.get("/api/analytics/reviews").status_code == 200
    path.write_text("{malformed")
    assert analyzed.get("/api/analytics/reviews").status_code == 200
    path.write_bytes(original)


@pytest.mark.parametrize("params", [{"rating": 9}, {"sentiment": "angry"}, {"dimension": "Parking"}])
def test_invalid_filters(analyzed, params):
    assert analyzed.get("/api/analytics/reviews", params=params).status_code == 422


def test_total_failure_keeps_previous_results(analyzed, settings):
    target = settings.processed_dir / "analysis.json"
    before = target.read_bytes()

    def broken(schema, data):
        raise LLMResponseError("nope")

    llm = FakeLLM(broken)
    llm.model = "other-model"  # bypasses the cache
    with pytest.raises(LLMResponseError, match="every review"):
        run_analysis(settings, llm, quiet)
    assert target.read_bytes() == before
