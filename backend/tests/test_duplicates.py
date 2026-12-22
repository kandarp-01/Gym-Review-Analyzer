from collections import Counter

from app.preprocessing.csv_loader import load_dataset
from app.preprocessing.deduplicator import deduplicate
from app.preprocessing.review_normalizer import normalize
from tests.conftest import make_row


def _dedupe(write_csv, rows):
    return deduplicate(normalize(load_dataset(write_csv(rows)).df, Counter()))


def test_shared_reviews_id_is_not_a_duplicate(write_csv):
    rows = [make_row(review_id=f"r{i}", reviews_id="same-feed") for i in range(20)]
    kept, duplicates = _dedupe(write_csv, rows)
    assert len(kept) == 20 and not duplicates


def test_same_review_id(write_csv):
    kept, duplicates = _dedupe(write_csv, [make_row(), make_row()])
    assert len(kept) == 1
    assert duplicates[0]["reason"].startswith("duplicate_review_id:")


def test_same_review_id_different_content_is_flagged(write_csv):
    _, duplicates = _dedupe(write_csv, [make_row(), make_row(review_text="Edited later")])
    assert duplicates[0]["reason"].startswith("duplicate_review_id_conflicting_content")


def test_different_ids_same_text_both_kept(write_csv):
    kept, _ = _dedupe(write_csv, [make_row(), make_row(review_id="r2")])
    assert len(kept) == 2


def test_missing_id_matches_on_link(write_csv):
    link = "https://maps.example/review/1"
    kept, duplicates = _dedupe(write_csv, [make_row(review_link=link), make_row(review_id="", review_link=link)])
    assert len(kept) == 1
    assert duplicates[0]["reason"].startswith("duplicate_review_link")


def test_missing_id_matches_on_author_text_date(write_csv):
    kept, duplicates = _dedupe(write_csv, [make_row(review_id=""), make_row(review_id="")])
    assert len(kept) == 1
    assert duplicates[0]["reason"].startswith("duplicate_author_text_date")


def test_id_less_copy_before_the_original_keeps_the_original(write_csv):
    kept, _ = _dedupe(write_csv, [make_row(review_id=""), make_row()])
    assert [r["review_id"] for r in kept] == ["r1"]


def test_similar_text_from_different_customers_is_kept(write_csv):
    rows = [make_row(review_id="", author_id="a1"), make_row(review_id="", author_id="a2")]
    assert len(_dedupe(write_csv, rows)[0]) == 2


def test_not_enough_evidence_means_no_removal(write_csv):
    row = make_row(review_id="", author_id="", author_title="")
    assert len(_dedupe(write_csv, [row, row])[0]) == 2
