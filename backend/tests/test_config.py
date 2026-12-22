from app.config import get_settings


def test_overall_report_timeout_defaults_to_600(monkeypatch):
    monkeypatch.delenv("OLLAMA_OVERALL_REPORT_TIMEOUT", raising=False)

    assert get_settings().ollama_overall_report_timeout == 600


def test_overall_report_timeout_reads_environment_override(monkeypatch):
    monkeypatch.setenv("OLLAMA_OVERALL_REPORT_TIMEOUT", "725.5")

    assert get_settings().ollama_overall_report_timeout == 725.5


def test_overall_report_num_predict_defaults_to_4096(monkeypatch):
    monkeypatch.delenv("OLLAMA_OVERALL_REPORT_NUM_PREDICT", raising=False)

    assert get_settings().ollama_overall_report_num_predict == 4096


def test_overall_report_num_predict_reads_environment_override(monkeypatch):
    monkeypatch.setenv("OLLAMA_OVERALL_REPORT_NUM_PREDICT", "5000")

    assert get_settings().ollama_overall_report_num_predict == 5000
