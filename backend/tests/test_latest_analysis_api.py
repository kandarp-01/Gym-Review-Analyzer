import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.preprocessing import RunStatus


@pytest.fixture
def latest_client(settings):
    app = create_app(settings)
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    return TestClient(app), app.state.analysis, settings.processed_dir


def metadata(status="complete", **extra):
    return {"generated_at": "2026-01-01T00:00:00Z", "completeness": {
        "status": status, "input_reviews": 8, "classification_failures": 0,
        "sentiment_failures": 0, "classified_reviews": 8,
        "sentiment_processed_reviews": 8, "unexpected": "hidden"},
        "failures": {"classification": {}, "sentiment": {}, "summaries": {}},
        "traceback": "/private/path secret stack", **extra}


@pytest.mark.parametrize("state,complete,expected", [
    ("completed", "complete", "complete"), ("completed", "partial", "partial"),
    ("failed", "failed", "failed")])
def test_latest_terminal_statuses(latest_client, state, complete, expected):
    client, service, processed = latest_client
    service._status = RunStatus(state=state)
    (processed / "analysis_run_status.json").write_text(json.dumps(metadata(complete)))
    body = client.get("/api/analysis/latest").json()
    assert body["execution"]["state"] == state
    assert body["completeness_status"] == expected
    assert body["run"]["completeness"]["status"] == expected
    assert body["run"]["completeness"]["input_reviews"] == 8
    assert body["metadata_state"] == "available"
    assert "unexpected" not in json.dumps(body) and "traceback" not in json.dumps(body)


def test_running_does_not_pair_old_metadata_and_success_flag_is_independent(latest_client):
    client, service, processed = latest_client
    service._status = RunStatus(state="running")
    (processed / "analysis_run_status.json").write_text(json.dumps(metadata()))
    (processed / "analysis.json").write_text("{}")
    body = client.get("/api/analysis/latest").json()
    assert body["execution"]["state"] == "running"
    assert body["run"] is None and body["completeness_status"] == "unknown"
    assert body["has_successful_analysis"] is True


@pytest.mark.parametrize("content,metadata_state", [
    (None, "missing"), ("{bad", "malformed"),
    (json.dumps({"completeness": {"status": "complete"}}), "incomplete"),
    (json.dumps(metadata("bogus")), "incomplete"),
    (json.dumps(metadata("complete", generated_at=42)), "incomplete"),
])
def test_missing_malformed_and_invalid_metadata(latest_client, content, metadata_state):
    client, service, processed = latest_client
    service._status = RunStatus(state="completed")
    if content is not None:
        (processed / "analysis_run_status.json").write_text(content)
    body = client.get("/api/analysis/latest").json()
    assert body["run"] is None and body["completeness_status"] == "unknown"
    assert body["metadata_state"] == metadata_state


def test_failed_run_keeps_success_indicator_and_status_endpoint_contract(latest_client):
    client, service, processed = latest_client
    service._status = RunStatus(state="failed", error="safe")
    (processed / "analysis.json").write_text("{}")
    (processed / "analysis_run_status.json").write_text(json.dumps(metadata("failed", failures={
        "classification": {"r": "private review text /private/file traceback"},
        "sentiment": {}, "summaries": {}})))
    body = client.get("/api/analysis/latest").json()
    assert body["has_successful_analysis"] is True
    assert body["run"]["failure_counts"]["classification"] == 1
    rendered = json.dumps(body)
    assert "private review text" not in rendered and "/private/file" not in rendered and "traceback" not in rendered
    assert client.get("/api/analysis/status").json() == {"state": "failed", "stage": None, "error": "safe"}
