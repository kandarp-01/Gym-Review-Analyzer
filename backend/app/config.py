import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    input_filename: str
    log_level: str
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    ollama_timeout: float = 300
    ollama_overall_report_timeout: float = 600
    ollama_keep_alive: str = "5m"
    ollama_num_parallel: int = 1
    ollama_num_ctx: int = 8192
    ollama_num_predict: int = 3072
    ollama_overall_report_num_predict: int = 4096
    llm_max_retries: int = 5
    llm_timeout_seconds: float = 90
    classification_batch_size: int = 10
    sentiment_batch_size: int = 10
    summary_batch_size: int = 40
    chat_retrieval_limit: int = 8
    chat_retrieval_score_threshold: float = 0.35
    chat_context_char_budget: int = 12000
    chat_num_predict: int = 3072

    @property
    def input_path(self) -> Path:
        return self.data_dir / "raw" / self.input_filename

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"


def _positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f"{name} must be 1 or more, got {value}")
    return value


def get_settings() -> Settings:
    return Settings(
        data_dir=Path(os.getenv("DATA_DIR", BACKEND_DIR / "data")),
        input_filename=os.getenv("INPUT_FILENAME", "reviews.csv"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        llm_provider=os.getenv("LLM_PROVIDER", "ollama").lower(),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen3:8b"),
        ollama_timeout=float(os.getenv("OLLAMA_TIMEOUT", "300")),
        ollama_overall_report_timeout=float(os.getenv("OLLAMA_OVERALL_REPORT_TIMEOUT", "600")),
        ollama_keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "5m"),
        ollama_num_ctx=_positive_int("OLLAMA_NUM_CTX", 8192),
        ollama_num_predict=_positive_int("OLLAMA_NUM_PREDICT", 3072),
        ollama_overall_report_num_predict=_positive_int("OLLAMA_OVERALL_REPORT_NUM_PREDICT", 4096),
        llm_max_retries=_positive_int("LLM_MAX_RETRIES", 5),
        llm_timeout_seconds=_positive_int("LLM_TIMEOUT_SECONDS", 90),
        classification_batch_size=_positive_int("CLASSIFICATION_BATCH_SIZE", 10),
        sentiment_batch_size=_positive_int("SENTIMENT_BATCH_SIZE", 10),
        summary_batch_size=_positive_int("SUMMARY_BATCH_SIZE", 40),
        chat_retrieval_limit=_positive_int("CHAT_RETRIEVAL_LIMIT", 8),
        chat_retrieval_score_threshold=float(os.getenv("CHAT_RETRIEVAL_SCORE_THRESHOLD", "0.35")),
        chat_context_char_budget=_positive_int("CHAT_CONTEXT_CHAR_BUDGET", 12000),
        chat_num_predict=_positive_int("CHAT_NUM_PREDICT", 3072),
    )
