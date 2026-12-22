import pandas as pd
import pytest

from app.exceptions import InputFileNotFoundError, InvalidDatasetError
from app.preprocessing.csv_loader import load_dataset
from tests.conftest import make_row


@pytest.mark.parametrize("encoding,text", [
    ("utf-8", "Great 💪"), ("utf-8-sig", "Great 💪"), ("utf-16", "बहुत अच्छा"), ("cp1252", "Café is nice"),
])
def test_encodings(write_csv, encoding, text):
    loaded = load_dataset(write_csv([make_row(review_text=text)], encoding))
    assert loaded.df["review_text"].tolist() == [text]
    assert loaded.df.columns[0] == "query"


def test_multiline_text_stays_one_record(write_csv):
    loaded = load_dataset(write_csv([make_row(review_text="line one\nline two"), make_row()]))
    assert len(loaded.df) == 2
    assert loaded.df.index.tolist() == [2, 4]


def test_ids_stay_exact_strings(write_csv):
    loaded = load_dataset(write_csv([make_row(google_id="0012345678901234567890")]))
    assert loaded.df["google_id"].iloc[0] == "0012345678901234567890"


@pytest.mark.parametrize("content,message", [
    (b"", "empty"),
    (b"\n\n", "empty"),
    (b"review_text,review_rating\n", "no data rows"),
    (b"foo,bar\n1,2\n", "Required columns missing"),
    (b"review_text,review_text,review_rating\na,b,5\n", "Duplicate column"),
    (b'review_text,review_rating\n"never closed,5\nnext row,4\n', "Corrupt CSV"),
    (b"review_text,review_rating\na\x00b,5\n", "NUL"),
])
def test_unusable_files(settings, content, message):
    settings.input_path.write_bytes(content)
    with pytest.raises(InvalidDatasetError, match=message):
        load_dataset(settings.input_path)


def test_missing_file(settings):
    with pytest.raises(InputFileNotFoundError):
        load_dataset(settings.input_path)


def test_unsupported_extension(tmp_path):
    path = tmp_path / "reviews.txt"
    path.write_text("x")
    with pytest.raises(InvalidDatasetError, match="Unsupported"):
        load_dataset(path)


def test_malformed_rows_are_quarantined(settings):
    settings.input_path.write_text("review_text,review_rating\ngood,5\ntoo,many,fields\nshort\nalso good,4\n")
    loaded = load_dataset(settings.input_path)
    assert loaded.df["review_text"].tolist() == ["good", "also good"]
    assert [m["source_row"] for m in loaded.malformed_rows] == [3, 4]


def test_missing_and_unexpected_columns(settings):
    settings.input_path.write_text("review_text,review_rating,surprise\ngood,5,x\n")
    loaded = load_dataset(settings.input_path)
    assert "review_id" in loaded.missing_columns
    assert loaded.unexpected_columns == ["surprise"]


def test_excel(tmp_path):
    path = tmp_path / "reviews.xlsx"
    pd.DataFrame([make_row(review_text="From Excel")]).to_excel(path, index=False)
    assert load_dataset(path).df["review_text"].tolist() == ["From Excel"]


def test_corrupt_excel(tmp_path):
    path = tmp_path / "reviews.xlsx"
    path.write_bytes(b"not a workbook")
    with pytest.raises(InvalidDatasetError, match="Excel"):
        load_dataset(path)
