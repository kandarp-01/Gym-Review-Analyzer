from evaluate_chat_e2e import ARMS, report, score


def test_scores_keep_citation_and_support_separate_and_never_pass_on_empty():
    analysis = {"reviews": [{"review_id": i, "original_review": "x", "dimensions": [{"name": "D", "sentiment": "negative"}]}
                            for i in ("a", "b")]}
    empty = score(analysis, {}, "D", None)
    assert empty["citation_id_exists_rate"] is None and empty["claim_support_rate"] is None
    trace = {"retrieved_ids": ["a"], "context_ids": ["a"], "dimensions": ["D"], "claim_checks": [
        {"review_ids": ["a"], "supported": True, "reason": ""},
        {"review_ids": ["b"], "supported": False, "reason": "terms_not_in_evidence"}]}
    result = score(analysis, trace, "D", None)
    assert result["citation_id_exists_rate"] == 1 and result["citation_in_context_rate"] == 0.5
    assert result["claim_support_rate"] == 0.5 and result["retrieval_recall_proxy"] == 0.5
    rows = [{"question_id": "q", "configuration_id": arm, "arm_order": 1, "status": "success", "api_ms": 10,
             "model_resident_before": True, "trace": trace, "scores": result} for arm in ARMS]
    assert "| claim_support_rate | 0.5 | 0.5 |" in report(rows)
