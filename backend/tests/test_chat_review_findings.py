"""Regressions from independent review of the hardening change. Mocked: no model or embeddings."""
import pytest

from app.schemas.analysis import DIMENSIONS
from app.services import chat_routing
from app.services.chat_service import GroundedClaim, ChatService, ReviewDocuments
from tests.test_chat_hardening import CLEAN, EQUIP, STAFF, client_for, dataset, lexical_service, route


def check(claim, text, sentiment="positive", dim=STAFF, stats=None):
    records = [{"review_id": "r1", "original_review": text, "dimensions": [{"name": dim, "sentiment": sentiment}]}]
    return ChatService.validate_claims([GroundedClaim(text=claim, review_ids=["r1"])], records, stats or {})[1][0]


@pytest.mark.parametrize("claim", [
    "Members do not like the trainers.", "Members are not satisfied with the trainers.",
    "Trainers need improvement.", "Trainers are the worst."])
def test_claims_opposite_to_the_evidence_are_rejected(claim):
    assert not check(claim, "Trainers are very friendly and helpful")["supported"]


def test_negation_is_respected():
    assert not check("No complaints about dirty washrooms were raised.", "Washrooms are dirty.", "negative", CLEAN)["supported"]
    assert not check("Trainers harass women.", "Trainers help women a lot, nobody will harass you.")["supported"]
    assert check("Some machines are not working.", "The machine is not working", "negative", EQUIP)["supported"]


def test_numbers_must_belong_to_the_named_subject_and_polarity():
    stats = {"comparison": [
        {"dimension": CLEAN, "total_mentions": 10, "negative_percent": 10.0, "positive_percent": 90.0},
        {"dimension": EQUIP, "total_mentions": 7, "negative_percent": 80.0}]}
    for claim in ("80% of washroom mentions are negative.", "Washrooms are dirty, with 7 complaints.",
                  "90% of washroom mentions are dirty."):
        assert check(claim, "Washrooms are dirty", "negative", CLEAN, stats)["reason"] == "unsupported_number", claim
    assert check("10% of washroom mentions are dirty.", "Washrooms are dirty", "negative", CLEAN, stats)["supported"]


def test_identical_claims_are_said_once():
    claim = GroundedClaim(text="Trainers are friendly.", review_ids=["f"])
    records = [{"review_id": "f", "original_review": "Friendly trainers.", "dimensions": []}]
    assert len(ChatService.validate_claims([claim, claim], records, {})[0]) == 1


def test_contradicting_reviews_are_disclosed():
    records = [{"review_id": f"r{i}", "original_review": f"Rude trainers {i}",
                "dimensions": [{"name": STAFF, "sentiment": "negative"}]} for i in range(3)]
    records.append({"review_id": "f", "original_review": "Friendly trainers.",
                    "dimensions": [{"name": STAFF, "sentiment": "positive"}]})
    kept, _ = ChatService.validate_claims([GroundedClaim(text="Trainers are friendly.", review_ids=["f"])], records, {})
    assert "other reviews say otherwise" in kept[0]


@pytest.mark.parametrize("question", [
    "How many reviews mention parking?", "How many reviews complain about parking?",
    "How many people complain about showers being cold?"])
def test_counts_for_an_uncounted_topic_are_not_substituted(settings, question):
    service, data = lexical_service(settings)
    result = service.answer(data, question, [])
    assert "can't count" in result["answer"] and result["statistics"] == {}


def test_ranking_direction_and_volume(settings):
    service, data = lexical_service(settings)
    ask = lambda q: service.answer(data, q, [])["answer"]  # noqa: E731
    assert ask("Which dimension has the least negative feedback?").index(EQUIP) < 80
    assert ask("Which dimension has the most feedback?").startswith("Most mentioned")
    assert ask("Which dimension has the most feedback?").index(EQUIP) < ask("Which dimension has the most feedback?").index(CLEAN)


@pytest.mark.parametrize("data", [
    {"dimensions": [{"name": "D", "distribution": [1, 2]}]},
    {"dimensions": [{"name": "D", "distribution": {"positive": None}}]},
    {"reviews": [{"review_id": ["x"]}]}, {"reviews": [{"review_id": "a", "dimensions": ["x"]}]},
    {"completeness": {"status": ["x"]}}, {"dimensions": [{"name": "D", "summary": {"appreciated": ["x"]}}]},
    {"report": {"strengths": None}}])
def test_more_malformed_analysis_is_409_not_500(settings, data):
    client = client_for(settings, {"completeness": {"status": "complete"}} | data)
    response = client.post("/api/chat/message", json={"session_id": "s", "message": "How is cleanliness?"})
    assert response.status_code == 409


@pytest.mark.parametrize("question,intent", [
    ("What should the owner fix first?", "overall_negative"),
    ("Tell me the worst thing", "overall_negative"),
    ("Are the trainers good for beginners?", "dimension"),
    ("Is there a recent complaint about trainers?", "dimension"),
    ("What do customers say lately?", "overall"),
    ("Has sentiment improved recently?", "trend")])
def test_valid_questions_are_routed(question, intent):
    assert route(question).intent == intent


def test_pronoun_does_not_drag_an_unrelated_question_onto_the_last_subject():
    result = route("Do they have a pool?", ["How is cleanliness?"])
    assert (result.intent, result.dimensions) == ("topic", [])
    assert route("What about parking?", ["How is cleanliness?"]).intent == "topic"


@pytest.mark.parametrize("name", DIMENSIONS)
def test_every_suggested_question_retrieves_its_labelled_reviews(settings, name):
    service = ChatService(settings)
    service._docs = ReviewDocuments.prepare({"reviews": [{"review_id": "z", "original_review": "Sessions are fun",
                                                          "dimensions": [{"name": name, "sentiment": "positive"}]}]})
    routed = chat_routing.route(f"How is {name.lower()}?", [], list(DIMENSIONS))
    assert name in routed.dimensions
    assert service.retrieve(f"How is {name.lower()}?", dimension=name)
