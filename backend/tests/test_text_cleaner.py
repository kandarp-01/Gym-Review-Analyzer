import pytest

from app.preprocessing.text_cleaner import clean_text


@pytest.mark.parametrize("raw,expected", [
    ("Great<br>gym", "Great\ngym"),
    ("<b>Great</b> gym", "Great gym"),
    ("Tom &amp; Jerry", "Tom & Jerry"),
    ("  too    many   spaces  ", "too many spaces"),
    ("a\r\nb\rc", "a\nb\nc"),
    ("a\n\n\n\nb", "a\n\nb"),
    ("escaped\\nnewline", "escaped\nnewline"),
    ("bad\x07char\u200b", "badchar"),
    ("see https://example.com/x?y=1.", "see [URL]."),
    ("𝐁𝐞𝐬𝐭 gym", "Best gym"),
    ("a" * 40, "a" * 10),
])
def test_cleaning(raw, expected):
    assert clean_text(raw) == expected


@pytest.mark.parametrize("text", [
    "not good", "never again", "no AC", "I don't like it", "they didn't refund me", "I don’t recommend",
    "soooo good!!!", "Worst... ever?!", "Love it 💪🔥", "👩‍🏫 best coach", "I <3 this gym",
    "wait < 5 min, price > 2000", "₹25000000000000 lol", "ट्रेनर अच्छे नहीं हैं",
])
def test_meaning_is_preserved(text):
    assert clean_text(text) == text
