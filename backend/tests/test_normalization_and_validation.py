from collections import Counter

import pytest

from app.preprocessing.csv_loader import load_dataset
from app.preprocessing.review_normalizer import normalize, parse_datetime, parse_rating
from app.preprocessing.review_validator import validate
from tests.conftest import make_row


@pytest.mark.parametrize("raw,expected", [
    ("5", 5), ("4.0", 4), ("3,0", 3), (" 1 ", 1),
    ("0", None), ("6", None), ("4.5", None), ("abc", None), ("nan", None), (None, None),
])
def test_rating(raw, expected):
    assert parse_rating(raw) == expected


@pytest.mark.parametrize("timestamp,text,expected", [
    ("1717243200", None, "2024-06-01"),
    ("1717243200.0", "garbage", "2024-06-01"),
    (None, "06/01/2024 12:00:00", "2024-06-01"),
    ("junk", "2024-06-01", "2024-06-01"),
    (None, "31/31/2024", None),
    ("99999999999999", None, None),
    (None, "2999-01-01", None),
    (None, None, None),
])
def test_dates(timestamp, text, expected):
    result = parse_datetime(timestamp, text)
    assert (result.date().isoformat() if result else None) == expected


def _validated(write_csv, **overrides):
    return validate(normalize(load_dataset(write_csv([make_row(**overrides)])).df, Counter()))


def test_uses_review_rating_not_gym_average(write_csv):
    accepted, _ = _validated(write_csv, rating="4.3", review_rating="2")
    assert accepted[0]["rating"] == 2


def test_original_is_untouched(write_csv):
    accepted, _ = _validated(write_csv, review_text="  <b>Nice</b>   place ")
    assert accepted[0]["original_review"] == "  <b>Nice</b>   place "
    assert accepted[0]["cleaned_review"] == "Nice place"


@pytest.mark.parametrize("token", ["", "   ", "NaN", "None", "null"])
def test_null_tokens(write_csv, token):
    accepted, _ = _validated(write_csv, owner_answer=token)
    assert accepted[0]["owner_response"] is None


def test_all_source_columns_retained(write_csv):
    accepted, _ = _validated(write_csv, author_image="http://img", review_questions="{'Rooms': 5}")
    assert accepted[0]["source"] == make_row(author_image="http://img", review_questions="{'Rooms': 5}")


@pytest.mark.parametrize("overrides,warning", [
    ({"review_text": ""}, "empty_review_text"),
    ({"review_rating": ""}, "missing_rating"),
    ({"review_rating": "9"}, "invalid_rating"),
    ({"review_timestamp": ""}, "missing_date"),
    ({"review_timestamp": "junk"}, "invalid_date"),
    ({"review_likes": "many"}, "invalid_review_likes"),
    ({"review_id": ""}, "missing_review_id"),
])
def test_recoverable_problems_are_kept_with_a_warning(write_csv, overrides, warning):
    accepted, rejected = _validated(write_csv, **overrides)
    assert not rejected
    assert accepted[0]["warnings"] == [warning]


@pytest.mark.parametrize("rating", ["", "9"])
def test_no_text_and_no_valid_rating_is_rejected(write_csv, rating):
    accepted, rejected = _validated(write_csv, review_text="", review_rating=rating)
    assert not accepted
    assert rejected[0]["reason"].startswith("no_usable_content")
