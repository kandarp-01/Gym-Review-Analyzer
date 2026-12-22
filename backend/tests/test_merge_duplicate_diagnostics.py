import logging

from app.schemas.analysis import DimensionSummary, Point
from app.summarization.summarizer import _diagnose_duplicate_points


def summary(**categories):
    values = {name: [] for name in ("appreciated", "complaints", "observations", "patterns")}
    values.update(categories)
    return DimensionSummary(summary="", **values)


def point(text, *ids):
    return Point(text=text, review_ids=list(ids))


def test_detects_exact_duplicates_within_category_and_reports_citation_comparison(caplog):
    partials = [summary(appreciated=[point(" Good staff ", "R1"), point("good   STAFF", "R1")])]
    before = partials[0].model_dump()
    with caplog.at_level(logging.INFO):
        metrics = _diagnose_duplicate_points(partials)
    assert metrics["total_input_points"] == 2
    assert metrics["exact_duplicate_groups"] == 1
    assert metrics["duplicate_point_occurrences"] == 1
    assert metrics["duplicate_groups_with_identical_citation_sets"] == 1
    assert metrics["duplicate_groups_with_different_citation_sets"] == 0
    assert "citation_intersection_count=1" in caplog.text and "citation_union_count=1" in caplog.text
    assert "Good staff" not in caplog.text and "R1" not in caplog.text
    assert partials[0].model_dump() == before


def test_detects_duplicates_across_partials_and_categories(caplog):
    partials = [summary(observations=[point("Crowded", "R1", "R2")]),
                summary(observations=[point("  CROWDED  ", "R1", "R2")],
                        patterns=[point("crowded", "R2", "R3")])]
    with caplog.at_level(logging.INFO):
        metrics = _diagnose_duplicate_points(partials)
    assert metrics["total_input_points"] == 3
    assert metrics["exact_duplicate_groups"] == 1
    assert metrics["duplicate_point_occurrences"] == 2
    assert metrics["duplicate_groups_within_same_category"] == 1
    assert metrics["duplicate_groups_across_categories"] == 1
    assert metrics["duplicate_groups_with_identical_citation_sets"] == 0
    assert metrics["duplicate_groups_with_different_citation_sets"] == 1
    assert "P1.observations[1]" in caplog.text
    assert "R1" not in caplog.text and "Crowded" not in caplog.text


def test_nonduplicates_empty_categories_and_summaries_have_zero_duplicate_metrics():
    metrics = _diagnose_duplicate_points([
        summary(appreciated=[point("Different", "R1")]),
        summary(complaints=[point("Also different", "R2")]),
        summary(),
    ])
    assert metrics["total_input_points"] == 2
    assert metrics["exact_duplicate_groups"] == 0
    assert metrics["duplicate_point_occurrences"] == 0
    assert metrics["duplicate_serialized_chars_estimate"] == 0

