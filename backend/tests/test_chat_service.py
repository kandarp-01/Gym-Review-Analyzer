import pytest

from app.services.chat_service import ChatService, GroundedClaim, ReviewDocuments


def fixture_analysis():
    return {"completeness": {"status": "complete"}, "dimensions": [{"name": "Cleanliness and Hygiene", "review_count": 2, "distribution": {"positive": 1, "negative": 1, "neutral": 0, "mixed": 0}, "summary": "Mixed cleanliness feedback."}], "reviews": [{"review_id": "review-0001", "original_review": "The floor was dirty.", "rating": 2, "dimensions": [{"name": "Cleanliness and Hygiene", "sentiment": "negative"}]}, {"review_id": "review-0002", "original_review": "Very clean facility.", "rating": 5, "dimensions": [{"name": "Cleanliness and Hygiene", "sentiment": "positive"}]}], "report": {"perception": "Mixed customer feedback."}}


def test_documents_dedupe_and_keep_metadata():
    data = fixture_analysis(); data["reviews"].append(data["reviews"][0])
    docs = ReviewDocuments.prepare(data)
    assert len(docs) == 2
    assert docs[0]["metadata"]["rating"] == 2


def test_question_routing_scope_and_followup():
    dims = fixture_analysis()["dimensions"]
    assert ChatService.classify("How is Cleanliness and Hygiene?", [], dims)[0] == "dimension"
    assert ChatService.classify("Give me a meal plan", [], dims)[0] == "unsupported"
    assert ChatService.classify("What about it?", [{"role": "user", "content": "Cleanliness and Hygiene feedback"}], dims)[1] == dims[0]


def test_stats_and_citation_validation(settings):
    service = ChatService(settings)
    data = fixture_analysis()
    service.ensure_index = lambda _: False
    service.retrieve = lambda *_args, **_kwargs: []
    service._generation_model = type("Mock", (), {"generate": lambda *_a, **_k: type("Result", (), {"claims": [GroundedClaim(text="Customers appreciate clean facilities.", review_ids=["review-0002"])]})()})()
    result = service.answer(data, "What percentage of cleanliness mentions are negative?", [])
    assert result["statistics"]["negative_percent"] == 50
    assert "sources" not in result
    assert "50.0%" in result["answer"]
    assert ChatService.validate_answer("Review ID: invented-review-000", [], {}) is False


def test_fingerprint_changes_when_review_changes(settings):
    service = ChatService(settings)
    docs = ReviewDocuments.prepare(fixture_analysis())
    changed = ReviewDocuments.prepare(fixture_analysis())
    changed[0]["page_content"] += " changed"
    assert service._fingerprint_for(docs) != service._fingerprint_for(changed)


def test_lexical_retrieval_filters_irrelevant_documents(settings):
    service = ChatService(settings)
    service._docs = ReviewDocuments.prepare(fixture_analysis())
    results = service.retrieve("dirty floor")
    assert [r["metadata"]["review_id"] for r in results] == ["review-0001"]


def test_sentiment_and_dimension_filters_use_analysis_labels(settings):
    service = ChatService(settings)
    analysis = fixture_analysis()
    service._docs = ReviewDocuments.prepare(analysis)
    positive = service.retrieve("clean facility", dimension="Cleanliness and Hygiene", sentiment="positive")
    negative = service.retrieve("dirty floor", dimension="Cleanliness and Hygiene", sentiment="negative")
    unrelated = service.retrieve("dirty floor", dimension="Equipment and Infrastructure", sentiment="negative")
    assert [d["metadata"]["review_id"] for d in positive] == ["review-0002"]
    assert [d["metadata"]["review_id"] for d in negative] == ["review-0001"]
    assert unrelated == []


def test_unknown_question_is_rejected_without_llm(settings):
    service = ChatService(settings)
    service.ensure_index = lambda _: False
    result = service.answer(fixture_analysis(), "What is the weather?", [])
    assert result["status"] == "success"
    assert "only answer questions" in result["answer"]
    assert "sources" not in result


def test_synthesized_answer_does_not_expose_review_records(settings):
    service = ChatService(settings)
    service.ensure_index = lambda _: False
    service.retrieve = lambda *_args, **_kwargs: [{"metadata": {"review_id": "review-0002"}}]
    service._generation_model = type("Mock", (), {
        "generate": lambda *_a, **_k: type("Result", (), {
            "claims": [GroundedClaim(text="Customers appreciate the clean facility.", review_ids=["review-0002"])]
        })()
    })()

    result = service.answer(fixture_analysis(), "What do customers appreciate most?", [])

    assert result["answer"] == "Customers appreciate the clean facility (based on a single review)."
    assert "Floor was dirty." not in result["answer"]
    assert "sources" not in result


def test_computed_stat_answer_is_validated_against_analysis(settings):
    service = ChatService(settings)
    service.ensure_index = lambda _: False
    service.retrieve = lambda *_args, **_kwargs: []

    result = service.answer(fixture_analysis(), "What is the average rating?", [])

    assert result["answer"] == "The average rating is 3.5 across 2 analyzed reviews."
    assert "sources" not in result


def test_numeric_and_unknown_citation_claims_are_rejected():
    sources = [{"review_id": "review-0001", "rating": 2}]
    assert ChatService.validate_answer("[review:review-0001] had 2 stars", sources, {})
    assert not ChatService.validate_answer("100% are unhappy", sources, {})


def test_semantic_paraphrase_claim_is_retained():
    sources = [{"review_id": "review-0001", "original_review": "The staff is super nice."}]
    claims, checks = ChatService.validate_claims([GroundedClaim(text="Customers appreciate the friendly staff.", review_ids=["review-0001"])], sources, {})
    assert claims == ["Customers appreciate the friendly staff (based on a single review)."]
    assert checks[0]["supported"] is True


def test_claim_level_validation_keeps_supported_and_drops_unsupported():
    sources = [{"review_id": "review-0001", "original_review": "Knowledgeable trainer."}]
    claims, checks = ChatService.validate_claims([
        GroundedClaim(text="Customers value knowledgeable trainers.", review_ids=["review-0001"]),
        GroundedClaim(text="Exactly 90% of members are satisfied.", review_ids=["review-0001"]),
        GroundedClaim(text="Members praise the pool.", review_ids=["not-real-review-id"]),
    ], sources, {})
    assert claims == ["Customers value knowledgeable trainers (based on a single review)."]
    assert [entry["reason"] for entry in checks] == ["", "unsupported_number", "unknown_review_id"]


def test_insufficient_evidence_returns_no_source_cards(settings):
    service = ChatService(settings)
    service.ensure_index = lambda _: False
    service.retrieve = lambda *_args, **_kwargs: []
    result = service.answer(fixture_analysis(), "What do customers appreciate most?", [])
    assert "sources" not in result
    assert "couldn't find sufficient evidence" in result["answer"]


def test_model_fields_are_separate_and_cached(settings, monkeypatch):
    import app.services.chat_service as module
    service = ChatService(settings)
    embedder = type("Embedder", (), {"encode": lambda self, *a, **k: None})()
    service._embedding_model = embedder
    calls = []
    generation = type("Generation", (), {"generate": lambda self, *a, **k: calls.append(1) or type("Result", (), {"claims": [GroundedClaim(text="Members appreciate cleanliness.", review_ids=["review-0002"])]})()})()
    monkeypatch.setattr(module, "OllamaLLM", lambda _settings: generation)
    service.ensure_index = lambda _analysis: False
    service.retrieve = lambda *_args, **_kwargs: [{"metadata": {"review_id": "review-0002"}}]
    data = fixture_analysis()
    service.answer(data, "What do customers appreciate about Cleanliness and Hygiene?", [])
    service.answer(data, "What do customers appreciate about Cleanliness and Hygiene?", [])
    assert service._embedding_model is embedder
    assert service._generation_model is generation
    assert calls == [1, 1]


def test_index_build_does_not_initialize_generation_model(settings):
    import sys
    from types import SimpleNamespace

    service = ChatService(settings)
    model = type("MockEmbeddingModel", (), {
        "encode": lambda _self, texts, **_kwargs: SimpleNamespace(shape=(len(texts), 2))
    })()

    class MockIndex:
        def __init__(self, _dimensions):
            self.ntotal = 0

        def add(self, embeddings):
            self.ntotal = embeddings.shape[0]

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=lambda *_a, **_k: model))
    monkeypatch.setitem(sys.modules, "faiss", SimpleNamespace(IndexFlatIP=MockIndex, write_index=lambda *_a, **_k: None))
    try:
        service.ensure_index(fixture_analysis())
    finally:
        monkeypatch.undo()
    assert service._generation_model is None


def test_generation_initialization_failure_is_reported(settings, monkeypatch):
    import app.services.chat_service as module
    service = ChatService(settings)
    service.ensure_index = lambda _analysis: False
    service.retrieve = lambda *_args, **_kwargs: [{"metadata": {"review_id": "review-0002"}}]
    monkeypatch.setattr(module, "OllamaLLM", lambda _settings: (_ for _ in ()).throw(RuntimeError("init failed")))
    try:
        service.answer(fixture_analysis(), "What do customers appreciate about Cleanliness and Hygiene?", [])
    except RuntimeError as exc:
        assert "could not generate" in str(exc)
    else:
        raise AssertionError("generation initialization failure was swallowed")
