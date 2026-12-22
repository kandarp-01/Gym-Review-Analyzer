import json
import os
from dataclasses import replace

import httpx
import pytest

from app.exceptions import LLMFatalError, LLMResponseError
from app.llm.service import OllamaLLM
from app.schemas.analysis import DimensionSummary


@pytest.fixture
def settings(settings):
    return settings


def llm(settings, handler):
    instance = OllamaLLM(settings)
    instance._client.close()
    instance._client = httpx.Client(
        base_url="http://ollama.test/api", transport=httpx.MockTransport(handler)
    )
    return instance


def content():
    return {"summary": "ok", "appreciated": [], "complaints": [], "observations": [], "patterns": []}


@pytest.mark.parametrize(("stage", "expected_predict"), [
    ("DimensionSummary", 3072), ("Classification", 3072), ("OverallReport", 4096),
])
def test_structured_response_options_schema_and_content_only(settings, stage, expected_predict):
    def handler(request):
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert body["format"] == DimensionSummary.model_json_schema()
        assert body["think"] is False and body["options"] == {
            "temperature": 0, "num_ctx": 8192, "num_predict": expected_predict, "num_parallel": 1}
        return httpx.Response(200, json={"message": {"content": json.dumps(content()), "thinking": "ignore"}})
    assert llm(settings, handler).generate(
        DimensionSummary, "system", "user", diagnostic={"stage": stage}).summary == "ok"


def test_success_logs_all_ollama_timing_metrics_in_seconds(settings, caplog):
    caplog.set_level("INFO", logger="app.llm.service")
    response = {"message": {"content": json.dumps(content())}, "prompt_eval_count": 11,
        "prompt_eval_duration": 2_000_000_000, "eval_count": 7,
        "eval_duration": 3_500_000_000, "load_duration": 500_000_000}
    service = llm(settings, lambda request: httpx.Response(200, json=response))
    service.generate(DimensionSummary, "system", "user", diagnostic={"stage": "OverallReport", "summary_type": "overall"})
    line = next(record.message for record in caplog.records if "ollama_request_success" in record.message)
    assert "stage=OverallReport" in line and "summary_type=overall" in line
    assert "prompt_eval_count=11" in line and "prompt_eval_duration_seconds=2.0" in line
    assert "eval_count=7" in line and "eval_duration_seconds=3.5" in line
    assert "load_duration_seconds=0.5" in line and "total_request_duration_seconds=" in line
    assert "input_chars=" in line and "estimated_input_tokens=" in line and "request_id=" in line


def test_success_logs_missing_optional_timing_as_none(settings, caplog):
    caplog.set_level("INFO", logger="app.llm.service")
    service = llm(settings, lambda request: httpx.Response(200, json={"message": {"content": json.dumps(content())}}))
    service.generate(DimensionSummary, "system", "user")
    line = next(record.message for record in caplog.records if "ollama_request_success" in record.message)
    assert "prompt_eval_duration_seconds=None" in line
    assert "eval_duration_seconds=None" in line and "load_duration_seconds=None" in line


def test_read_timeout_logs_effective_timeout_and_elapsed(settings, caplog):
    service = llm(settings, lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("slow")))
    with pytest.raises(LLMFatalError):
        service.generate(DimensionSummary, "system", "user", diagnostic={"stage": "OverallReport"})
    line = next(record.message for record in caplog.records if "ollama_request_failure" in record.message)
    assert "stage=OverallReport" in line and "request_id=" in line
    assert "effective_read_timeout_seconds=600" in line and "request_elapsed_seconds=" in line


@pytest.mark.parametrize(
    ("stage", "overall_timeout", "expected_timeout"),
    [
        ("OverallReport", 600, 600),
        ("OverallReport", 725, 725),
        ("DimensionSummary", 600, 300),
        ("SentimentAnalysis", 600, 300),
    ],
)
def test_request_uses_stage_specific_timeout(settings, stage, overall_timeout, expected_timeout):
    seen = {}

    def handler(request):
        seen.update(request.extensions["timeout"])
        return httpx.Response(200, json={"message": {"content": json.dumps(content())}})

    service = llm(replace(settings, ollama_overall_report_timeout=overall_timeout), handler)
    service.generate(DimensionSummary, "system", "user", diagnostic={"stage": stage})

    assert seen["read"] == expected_timeout


def test_overall_report_timeout_failure_remains_fatal_and_logs_effective_timeout(settings, caplog):
    caplog.set_level("WARNING", logger="app.llm.service")
    configured = replace(settings, ollama_overall_report_timeout=600)
    service = llm(configured, lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("slow")))

    with pytest.raises(LLMFatalError, match="after 600s"):
        service.generate(DimensionSummary, "system", "user", diagnostic={"stage": "OverallReport"})

    line = next(record.message for record in caplog.records if "ollama_request_failure" in record.message)
    assert "effective_read_timeout_seconds=600" in line


def test_capture_disabled_by_default(settings, tmp_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_CAPTURE_REQUEST", raising=False)
    monkeypatch.setattr("app.llm.service.Path.resolve", lambda self: tmp_path / "app" / "llm" / "service.py")
    service = llm(settings, lambda request: httpx.Response(200, json={"message": {"content": json.dumps(content())}}))
    service.generate(DimensionSummary, "system", "user")
    assert not (tmp_path / "diagnostics" / "ollama").exists()


def test_capture_enabled_only_explicitly(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_CAPTURE_REQUEST", "1")
    monkeypatch.setattr("app.llm.service.Path.resolve", lambda self: tmp_path / "app" / "llm" / "service.py")
    service = llm(settings, lambda request: httpx.Response(200, json={"message": {"content": json.dumps(content())}}))
    service.generate(DimensionSummary, "system", "user", diagnostic={"summary_type": "merge"})
    files = list((tmp_path / "diagnostics" / "ollama").glob("*.json"))
    assert len(files) == 1 and (files[0].stat().st_mode & 0o777) == 0o600
    captured = json.loads(files[0].read_text())
    assert captured["summary_type"] == "merge"
    assert captured["request"]["messages"][0]["content"] == "system"


@pytest.mark.parametrize("response", [
    {"message": {"content": "not-json"}},
    {"message": {"thinking": "only thoughts"}},
    {"message": {"content": json.dumps({"summary": "missing fields"})}},
    {"message": {"content": json.dumps(content())}},  # no top-level model is valid: Ollama omits it in some responses
])
def test_invalid_or_missing_output_fails_safely(settings, response):
    service = llm(settings, lambda request: httpx.Response(200, json=response))
    if response.get("message", {}).get("content") == json.dumps(content()):
        assert service.generate(DimensionSummary, "s", "u").summary == "ok"
    else:
        with pytest.raises(LLMResponseError):
            service.generate(DimensionSummary, "s", "u")


@pytest.mark.parametrize("status", [404, 503, 500])
def test_http_failures_are_fatal(settings, status):
    service = llm(settings, lambda request: httpx.Response(status))
    with pytest.raises(LLMFatalError):
        service.generate(DimensionSummary, "s", "u")


@pytest.mark.parametrize("exc", [httpx.ConnectError("offline"), httpx.ReadTimeout("timeout")])
def test_connection_and_timeout_are_fatal(settings, exc):
    service = llm(settings, lambda request: (_ for _ in ()).throw(exc))
    with pytest.raises(LLMFatalError):
        service.generate(DimensionSummary, "s", "u")
