from app.summarization import prompts


def test_merge_prompt_prioritizes_distinct_supported_insights_and_preserves_citations():
    merge = prompts.MERGE
    assert "six points is a maximum, not a target or quota" in merge.lower()
    assert "fewer points" in merge.lower()
    assert "Do not create weak or repetitive points to fill available slots." in merge
    assert "concise, information-dense statement" in merge
    assert "do not restate the same idea in different words" in merge
    assert "only distinct, meaningful, sufficiently supported insights" in merge
    assert "avoid repeating the same underlying insight across categories, even with different wording." in merge.lower()
    assert "Do not combine unrelated insights merely to shorten the output." in merge
    assert "preserve accurate point-level review_ids" in merge.lower()
    assert "union only relevant ids that meet these selection criteria" in merge.lower()
    assert "only ids that genuinely support that specific point" in merge.lower()
    assert "only ids that genuinely support that specific point" in merge.lower()
    assert "do not repeat an id within a point" in merge.lower()
    assert "Do not invent evidence or citation IDs." in merge
    assert "Select up to 15 relevant citations per point" in merge
    assert "distinct, direct support" in merge
    assert "do not blindly union every citation" in merge.lower()
    assert "do not select citations merely to reach 15" in merge.lower()


def test_merge_prompt_defines_categories_and_preserves_summary_structure():
    merge = prompts.MERGE
    for instruction in (
        "appreciated: positive experiences and aspects reviewers value",
        "complaints: negative experiences and dissatisfaction",
        "observations: factual or neutral information that does not primarily express sentiment",
        "patterns: recurring themes or trends across reviews",
    ):
        assert instruction in merge
    for field in ("summary", "appreciated", "complaints", "observations", "patterns"):
        assert field in merge
