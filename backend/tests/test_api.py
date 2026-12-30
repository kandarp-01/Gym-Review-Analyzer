import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_row


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


@pytest.mark.parametrize("path", ["inspect", "report", "reviews"])
def test_404_before_any_data(client, path):
    assert client.get(f"/api/preprocessing/{path}").status_code == 404


def test_full_flow(client, write_csv):
    write_csv([make_row(review_id=f"r{i}") for i in range(25)])
    assert client.get("/api/preprocessing/inspect").json()["total_records"] == 25
    assert client.post("/api/preprocessing/run").status_code == 202
    assert client.get("/api/preprocessing/status").json()["state"] == "completed"
    assert client.get("/api/preprocessing/report").json()["valid_record_count"] == 25
    page = client.get("/api/preprocessing/reviews", params={"page": 2}).json()
    assert (page["total"], page["total_pages"], len(page["items"])) == (25, 2, 5)


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 1000}])
def test_pagination_bounds(client, params):
    assert client.get("/api/preprocessing/reviews", params=params).status_code == 422


def test_invalid_dataset_returns_422(client, settings):
    settings.input_path.write_text("foo,bar\n1,2\n")
    response = client.get("/api/preprocessing/inspect")
    assert response.status_code == 422
    assert "Required columns missing" in response.json()["detail"]


def test_failed_run_is_reported_in_status(client, settings):
    settings.input_path.write_bytes(b"")
    client.post("/api/preprocessing/run")
    status = client.get("/api/preprocessing/status").json()
    assert status["state"] == "failed" and "empty" in status["error"]


def test_concurrent_run_is_rejected(client):
    client.app.state.preprocessing.claim_run()
    assert client.post("/api/preprocessing/run").status_code == 409


def test_chat_api_returns_synthesized_contract_without_review_sources(client, settings):
    settings.processed_dir.mkdir(parents=True)
    (settings.processed_dir / "analysis.json").write_text(json.dumps({
        "completeness": {"status": "complete"},
        "reviews": [{"review_id": "r1", "original_review": "Very clean gym."}],
    }), encoding="utf-8")
    client.app.state.chat.answer = lambda *_args: {
        "answer": "Customers appreciate the clean environment.",
        "response_type": "insight",
        "statistics": {},
        "suggested_questions": [],
        "status": "success",
    }

    response = client.post("/api/chat/message", json={
        "session_id": "test-session",
        "message": "What do customers appreciate?",
    })

    assert response.status_code == 200
    assert response.json() == {
        "session_id": "test-session",
        "answer": "Customers appreciate the clean environment.",
        "response_type": "insight",
        "statistics": {},
        "suggested_questions": [],
        "status": "success",
    }
