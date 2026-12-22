import copy
import json
import sys

import pytest

from replay_ollama_capture import (diagnose_capture, diagnose_saved_response,
                                   analyze_response_content, main, request_with_current_prompt,
                                   request_with_current_schema, response_type_from_request,
                                   save_response_body)
from app.summarization import prompts
from app.schemas.analysis import DimensionSummary


def test_current_merge_prompt_replaces_only_system_message_and_preserves_capture():
    captured = {
        "model": "qwen3:8b",
        "messages": [{"role": "system", "content": "old prompt"},
                    {"role": "user", "content": '{"data": []}'}],
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 3072},
        "format": {"type": "json_schema"}, "stream": False,
    }
    original = copy.deepcopy(captured)
    request, replaced = request_with_current_prompt(captured, "merge")

    assert replaced is True
    assert request["messages"][0]["content"] == prompts.MERGE
    assert request["messages"][1] == original["messages"][1]
    assert {key: value for key, value in request.items() if key != "messages"} == {
        key: value for key, value in original.items() if key != "messages"
    }
    assert captured == original


def test_unknown_current_prompt_warns_and_preserves_request(capsys):
    captured = {"messages": [{"role": "system", "content": "captured"}]}
    request, replaced = request_with_current_prompt(captured, "missing")

    assert replaced is False
    assert request == captured
    assert "Warning:" in capsys.readouterr().err


def test_current_schema_replaces_only_format_and_preserves_capture():
    captured = {
        "model": "qwen3:8b", "messages": [{"role": "system", "content": "prompt"},
                                             {"role": "user", "content": "payload"}],
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 2048,
                    "num_parallel": 1},
        "format": {"old": "schema"}, "stream": False, "think": False,
    }
    original = copy.deepcopy(captured)

    request, replaced = request_with_current_schema(captured)

    assert replaced is True
    assert request["format"] == DimensionSummary.model_json_schema()
    assert request["format"]["$defs"]["Point"]["properties"]["review_ids"]["maxItems"] == 15
    assert {key: value for key, value in request.items() if key != "format"} == {
        key: value for key, value in original.items() if key != "format"
    }
    assert captured == original


def test_duplicate_diagnostic_only_loads_capture_without_creating_http_client(tmp_path, monkeypatch):
    capture = tmp_path / "merge.json"
    payload = {"dimension": "Equipment", "data": [
        {"summary": "", "appreciated": [{"text": "Good staff", "review_ids": ["R1"]}],
         "complaints": [], "observations": [], "patterns": []},
        {"summary": "", "appreciated": [{"text": " good   STAFF ", "review_ids": ["R2"]}],
         "complaints": [], "observations": [], "patterns": []},
    ]}
    captured = {"summary_type": "merge", "request": {"messages": [
        {"role": "user", "content": __import__("json").dumps(payload)}]}}
    capture.write_text(__import__("json").dumps(captured), encoding="utf-8")
    original = capture.read_bytes()
    def forbidden_client(*args, **kwargs):
        raise AssertionError("diagnostic-only mode must not construct an HTTP client")
    monkeypatch.setattr("replay_ollama_capture.httpx.Client", forbidden_client)

    metrics = diagnose_capture(capture)

    assert metrics["total_input_points"] == 2
    assert metrics["exact_duplicate_groups"] == 1
    assert capture.read_bytes() == original


def test_response_capture_saves_exact_bytes_with_restrictive_permissions(tmp_path):
    path = tmp_path / "diagnostics" / "response.json"
    body = b'{ "message" : { "content" : "exact bytes" } }\n'
    save_response_body(path, body)
    assert path.read_bytes() == body
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("save", [True, False])
def test_replay_preserves_request_and_saves_only_when_requested(tmp_path, monkeypatch, capsys, save):
    capture_path = tmp_path / "merge-capture.json"
    request = {"model": "qwen3:8b", "messages": [
        {"role": "system", "content": "system"},
        {"role": "user", "content": json.dumps({"summary": "", "appreciated": [], "complaints": [],
                                                    "observations": [], "patterns": []})}],
        "format": {}, "stream": False, "options": {"temperature": 0, "num_ctx": 8192,
                                                       "num_predict": 3072, "num_parallel": 1}}
    capture_path.write_text(json.dumps({"request": request}), encoding="utf-8")
    response_bytes = json.dumps({"message": {"content": request["messages"][1]["content"]}}).encode()
    observed = {}

    class FakeResponse:
        content = response_bytes
        def raise_for_status(self): pass
        def json(self): return json.loads(self.content)

    class FakeClient:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, url, json):
            observed.update(url=url, request=json)
            return FakeResponse()

    monkeypatch.setattr("replay_ollama_capture.httpx.Client", FakeClient)
    output_path = tmp_path / "diagnostics" / "response.json"
    monkeypatch.setattr(sys, "argv", ["replay_ollama_capture.py", str(capture_path)] +
                        (["--save-response", str(output_path)] if save else []))
    main()

    assert observed["url"] == "http://localhost:11434/api/chat"
    assert observed["request"] == request
    report = json.loads(capsys.readouterr().out)
    if save:
        assert output_path.read_bytes() == response_bytes
        assert report["response_saved_to"] == str(output_path)
    else:
        assert not output_path.exists()
        assert report["response_saved_to"] is None


def test_replay_current_prompt_schema_and_opt_in_capture_use_exact_outgoing_request(
        tmp_path, monkeypatch, capsys):
    capture_path = tmp_path / "merge-capture.json"
    request = {"model": "qwen3:8b", "messages": [
        {"role": "system", "content": "historical prompt"},
        {"role": "user", "content": "original payload"}],
        "format": {"historical": True}, "stream": False, "think": False,
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 2048,
                    "num_parallel": 1}}
    capture_path.write_text(json.dumps({"request": request}), encoding="utf-8")
    observed = {}

    class FakeResponse:
        content = json.dumps({"message": {"content": json.dumps({
            "summary": "safe", "appreciated": [], "complaints": [],
            "observations": [], "patterns": []})}}).encode()
        def raise_for_status(self): pass
        def json(self): return json.loads(self.content)

    class FakeClient:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, url, json):
            observed["request"] = copy.deepcopy(json)
            return FakeResponse()

    monkeypatch.setattr("replay_ollama_capture.httpx.Client", FakeClient)
    request_capture_path = tmp_path / "ollama-request.json"
    def fake_capture(body, **meta):
        observed.update(capture_body=copy.deepcopy(body), capture_meta=meta)
        return request_capture_path
    monkeypatch.setattr("replay_ollama_capture.capture_request", fake_capture)
    monkeypatch.setattr(sys, "argv", ["replay_ollama_capture.py", str(capture_path),
                                      "--use-current-prompt", "merge", "--use-current-schema",
                                      "--num-predict", "4096"])
    monkeypatch.setenv("OLLAMA_CAPTURE_REQUEST", "1")

    main()

    report = json.loads(capsys.readouterr().out)
    assert observed["request"] == observed["capture_body"]
    assert observed["request"]["messages"][0]["content"] == prompts.MERGE
    assert observed["request"]["messages"][1]["content"] == "original payload"
    assert observed["request"]["format"] == DimensionSummary.model_json_schema()
    assert observed["request"]["options"] == {"temperature": 0, "num_ctx": 8192,
                                                 "num_predict": 4096, "num_parallel": 1}
    assert observed["capture_meta"]["summary_type"] == "merge"
    assert observed["capture_meta"]["stage"] == "DimensionSummary"
    assert report["request_saved_to"] == str(request_capture_path)


def test_saved_response_diagnostics_validate_metrics_duplicates_and_empty_categories(tmp_path):
    point = {"text": "Same point", "review_ids": [f"R{i}" for i in range(15)]}
    other = {"text": " same   POINT ", "review_ids": ["R0", "R1"]}
    generated = {"summary": "Same point", "appreciated": [point, other],
                 "complaints": [], "observations": [], "patterns": []}
    path = tmp_path / "response.json"
    path.write_text(json.dumps({"message": {"content": json.dumps(generated)}}), encoding="utf-8")

    result = diagnose_saved_response(path, "DimensionSummary")

    assert result["valid_json"] is True
    assert result["pydantic_validation"] == "passed"
    composition = result["output_composition"]
    assert composition["total_points"] == 2
    assert composition["point_text_chars"] == len("Same point") + len(" same   POINT ")
    assert composition["points_exceeding_15_citations"] == 0
    assert composition["citation_references"] == 17
    assert composition["unique_citation_ids"] == 15
    duplicate = composition["exact_duplicate_groups_within_categories"][0]
    assert duplicate["citation_intersection_count"] == 2
    assert duplicate["citation_union_count"] == 15
    assert duplicate["citation_sets_identical"] is False
    assert composition["categories"]["complaints"]["empty"] is True
    assert composition["summary_point_similarity_candidates"]


def test_invalid_saved_response_raises_without_http_client(tmp_path, monkeypatch):
    path = tmp_path / "bad.json"
    path.write_text("not json", encoding="utf-8")
    monkeypatch.setattr("replay_ollama_capture.httpx.Client",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("HTTP forbidden")))
    with pytest.raises(json.JSONDecodeError):
        diagnose_saved_response(path)


def test_saved_response_reports_cross_category_duplicates_separately(tmp_path):
    generated = {"summary": "brief", "appreciated": [{"text": "Shared", "review_ids": ["R1"]}],
                 "complaints": [], "observations": [{"text": " shared ", "review_ids": ["R1", "R2"]}],
                 "patterns": []}
    path = tmp_path / "response.json"
    path.write_text(json.dumps({"message": {"content": json.dumps(generated)}}), encoding="utf-8")

    result = diagnose_saved_response(path, "DimensionSummary")

    composition = result["output_composition"]
    assert composition["exact_duplicate_occurrences"] == 1
    assert composition["exact_duplicate_groups_within_categories"] == []
    assert composition["exact_duplicate_groups_across_categories"][0]["citation_intersection_count"] == 1
    assert composition["exact_duplicate_groups_across_categories"][0]["citation_union_count"] == 2


def test_schema_invalid_response_is_valid_json_with_safe_validation_diagnostics(tmp_path):
    path = tmp_path / "response.json"
    path.write_text(json.dumps({"message": {"content": json.dumps({"summary": "missing arrays"})}}), encoding="utf-8")
    result = diagnose_saved_response(path, "DimensionSummary")
    assert result["valid_json"] is True
    assert result["pydantic_validation"] == "failed"
    assert result["validation_diagnostics"]["error_count"] == 4
    assert all("location" in error and "type" in error for error in result["validation_diagnostics"]["errors"])


def test_valid_json_and_valid_pydantic_response_are_reported_separately():
    content = json.dumps({"summary": "safe", "appreciated": [], "complaints": [],
                          "observations": [], "patterns": []})
    result = analyze_response_content(content, "DimensionSummary")
    assert result["valid_json"] is True
    assert result["pydantic_validation"] == "passed"
    assert result["validation_diagnostics"] == {"error_count": 0, "errors": []}


def test_valid_json_with_too_many_citations_reports_safe_validation_details():
    secret_text = "PRIVATE_REVIEW_TEXT_SENTINEL"
    secret_id = "PRIVATE_REVIEW_ID_SENTINEL"
    content = json.dumps({"summary": secret_text,
        "appreciated": [{"text": secret_text, "review_ids": [secret_id] + [f"R{i}" for i in range(15)]}],
        "complaints": [], "observations": [], "patterns": []})
    result = analyze_response_content(content, "DimensionSummary")
    report = json.dumps(result)
    assert result["valid_json"] is True
    assert result["pydantic_validation"] == "failed"
    assert result["validation_diagnostics"]["error_count"] == 1
    assert result["validation_diagnostics"]["errors"] == [{
        "type": "too_long", "location": ["appreciated", 0, "review_ids"],
        "expected_constraint": {"max_length": 15},
    }]
    assert secret_text not in report and secret_id not in report


def test_invalid_json_is_not_sent_to_pydantic_validation(monkeypatch):
    monkeypatch.setattr("replay_ollama_capture.validate_response",
                        lambda parsed: (_ for _ in ()).throw(AssertionError("validation must not run")))
    result = analyze_response_content('{"summary":')
    assert result["valid_json"] is False
    assert result["pydantic_validation"] == "not_run_invalid_json"
    assert result["validation_diagnostics"] is None


def test_overall_report_validates_with_overall_report_model():
    content = json.dumps({"perception": "Good", "strengths": [], "weaknesses": [],
        "frequent_complaints": [], "improvement_areas": [], "satisfaction_patterns": [],
        "recommendations": []})
    result = analyze_response_content(content, "OverallReport")
    assert result["valid_json"] is True and result["pydantic_validation"] == "passed"
    assert result["output_composition"] is None


def test_invalid_overall_report_has_overall_field_errors():
    result = analyze_response_content('{"perception":"Good"}', "OverallReport")
    assert result["valid_json"] is True and result["pydantic_validation"] == "failed"
    assert {error["location"][0] for error in result["validation_diagnostics"]["errors"]} >= {
        "strengths", "weaknesses", "recommendations"}


def test_unknown_response_type_does_not_guess_dimension_summary():
    result = analyze_response_content(json.dumps({"summary": "ok"}), None)
    assert result["valid_json"] is True
    assert result["pydantic_validation"] == "not_run_unknown_response_type"
    assert result["validation_diagnostics"] is None
    assert result["output_composition"] is None


def test_response_type_identified_from_captured_overall_schema():
    assert response_type_from_request({"format": {"properties": {
        "perception": {}, "strengths": {}, "weaknesses": {}, "frequent_complaints": {},
        "improvement_areas": {}, "satisfaction_patterns": {}, "recommendations": {}}}}) == "OverallReport"
