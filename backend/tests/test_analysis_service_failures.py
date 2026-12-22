import json

import pytest

from app.exceptions import LLMFatalError
from app.services import analysis_service
from app.services.analysis_service import AnalysisService


class FakeLLM:
    model = "fake"
    usage = {}


@pytest.mark.parametrize("failure", [LLMFatalError("secret"), RuntimeError("secret")])
def test_execute_persists_safe_failed_metadata_and_preserves_analysis(settings, tmp_path, monkeypatch, failure):
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    analysis_file = settings.processed_dir / "analysis.json"
    analysis_file.write_text('{"previous":"success"}')
    monkeypatch.setattr(analysis_service, "run_analysis", lambda *args: (_ for _ in ()).throw(failure))

    service = AnalysisService(settings)
    service.execute(FakeLLM())

    assert service.status.state == "failed"
    assert analysis_file.read_text() == '{"previous":"success"}'
    metadata = json.loads((settings.processed_dir / "analysis_run_status.json").read_text())
    assert metadata["completeness"]["status"] == "failed"
    assert "secret" not in json.dumps(metadata)
    assert set(metadata) == {"generated_at", "completeness", "failures"}


def test_metadata_write_failure_does_not_mask_analysis_error(settings, monkeypatch):
    error = LLMFatalError("original failure")
    monkeypatch.setattr(analysis_service, "run_analysis", lambda *args: (_ for _ in ()).throw(error))
    monkeypatch.setattr(analysis_service, "_persist_run_metadata", lambda *args: (_ for _ in ()).throw(OSError("disk")))

    service = AnalysisService(settings)
    service.execute(FakeLLM())

    assert service.status.state == "failed"
