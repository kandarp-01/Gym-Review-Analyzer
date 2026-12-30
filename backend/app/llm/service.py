"""The sole integration boundary for the local Ollama model."""

import logging
import json
import uuid
import time
import os
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.exceptions import LLMFatalError, LLMResponseError

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def _capture_request(request_body: dict, *, request_id: str, summary_type: str, stage: str, model: str) -> None:
    """Opt-in local capture for reproducing a request; contents are never logged."""
    if os.getenv("OLLAMA_CAPTURE_REQUEST") != "1":
        return
    directory = Path(__file__).resolve().parents[2] / "diagnostics" / "ollama"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        directory.chmod(0o700)
    except OSError:
        pass
    record = {"request_id": request_id, "summary_type": summary_type, "stage": stage,
              "model": model, "captured_at": datetime.now(timezone.utc).isoformat(), "request": request_body}
    path = directory / f"ollama-{request_id}.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(record, output, ensure_ascii=False, indent=2)


class StructuredLLM(Protocol):
    model: str
    usage: Counter

    def generate(self, schema: type[T], system: str, user: str, *, diagnostic: dict | None = None) -> T: ...


class OllamaLLM:
    PARSE_ATTEMPTS = 2

    def __init__(self, settings: Settings):
        if settings.llm_provider != "ollama":
            raise LLMFatalError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")
        self.model = settings.ollama_model
        self.usage: Counter = Counter()
        self._settings = settings
        self._client = httpx.Client(base_url=f"{settings.ollama_base_url}/api", timeout=settings.ollama_timeout)

    @staticmethod
    def _repair_request(body: dict, content: str, error: Exception) -> dict:
        """Ask for a correction instead of re-sending the identical request."""
        if isinstance(error, ValidationError):
            problem = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:5])
        else:
            problem = str(error)[:200]
        messages = body["messages"][:2] + ([{"role": "assistant", "content": content[:4000]}] if content else [])
        messages.append({"role": "user", "content": f"That reply was invalid ({problem}). Reply with only JSON matching the required schema."})
        return {**body, "messages": messages}

    def generate(self, schema: type[T], system: str, user: str, *, diagnostic: dict | None = None) -> T:
        diagnostic = {} if diagnostic is None else diagnostic
        stage = diagnostic.get("stage", schema.__name__)
        effective_timeout = (
            self._settings.ollama_overall_report_timeout
            if stage == "OverallReport"
            else self._settings.ollama_timeout
        )
        effective_num_predict = (
            self._settings.ollama_overall_report_num_predict
            if stage == "OverallReport"
            else diagnostic.get("num_predict") or self._settings.ollama_num_predict
        )
        summary_type = diagnostic.get("summary_type", "not_applicable")
        batch_number = diagnostic.get("batch_number", 1)
        batch_size = diagnostic.get("batch_size", 1)
        request_id = uuid.uuid4().hex
        try:
            payload = json.loads(user)
            review_count = len(payload) if isinstance(payload, list) else 1
        except (ValueError, TypeError):
            review_count = 0
        input_chars = len(system) + len(user)
        # Conservative character-based estimate; Ollama's prompt_eval_count is authoritative.
        input_token_estimate = (input_chars + 3) // 4
        if summary_type == "merge":
            logger.info("ollama_merge_config model=%s schema_chars=%d num_predict=%d num_ctx=%d timeout=%s",
                self.model, len(json.dumps(schema.model_json_schema(), separators=(",", ":"))),
                effective_num_predict, self._settings.ollama_num_ctx, effective_timeout)
        error: Exception | None = None
        request_body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": schema.model_json_schema(), "stream": False, "think": False,
            "keep_alive": self._settings.ollama_keep_alive,
            "options": {"temperature": 0, "num_ctx": self._settings.ollama_num_ctx,
                        "num_predict": effective_num_predict, "num_parallel": self._settings.ollama_num_parallel},
        }
        for attempt in range(1, self.PARSE_ATTEMPTS + 1):
            self.usage["calls"] += 1
            try:
                request_started = time.monotonic()
                logger.info("ollama_request_start stage=%s summary_type=%s batch_number=%s batch_size=%s request_id=%s effective_timeout_seconds=%s effective_num_predict=%s input_chars=%d input_tokens_est=%d", stage, summary_type, batch_number, batch_size, request_id, effective_timeout, effective_num_predict, input_chars, input_token_estimate)
                _capture_request(request_body, request_id=request_id if attempt == 1 else f"{request_id}-{attempt}", summary_type=summary_type, stage=stage, model=self.model)
                response = self._client.post("/chat", json=request_body, timeout=effective_timeout)
                response_received = time.monotonic()
                total_request_duration = response_received - request_started
                data = response.json() if response.status_code < 400 else {}
                if response.status_code == 404:
                    raise LLMFatalError(f"Ollama model '{self.model}' is unavailable; pull it with ollama pull {self.model}.")
                if response.status_code >= 500:
                    raise LLMFatalError(f"Ollama server error ({response.status_code}): {response.text[:500]}")
                response.raise_for_status()
                data = response.json()
                seconds = lambda name: (data[name] / 1_000_000_000
                                         if isinstance(data.get(name), (int, float)) else None)
                logger.info(
                    "ollama_request_success stage=%s summary_type=%s request_id=%s input_chars=%d "
                    "estimated_input_tokens=%d prompt_eval_count=%s prompt_eval_duration_seconds=%s "
                    "eval_count=%s eval_duration_seconds=%s total_request_duration_seconds=%.3f "
                    "load_duration_seconds=%s effective_timeout_seconds=%s effective_num_predict=%s",
                    stage, summary_type, request_id, input_chars, input_token_estimate,
                    data.get("prompt_eval_count"), seconds("prompt_eval_duration"),
                    data.get("eval_count"), seconds("eval_duration"), total_request_duration,
                    seconds("load_duration"), effective_timeout, effective_num_predict)
                diagnostic.setdefault("metrics", []).append(
                    {"attempt": attempt, "request_ms": round(total_request_duration * 1000, 1),
                     **{k: data.get(k) for k in ("prompt_eval_count", "eval_count", "prompt_eval_duration",
                                                 "eval_duration", "load_duration", "done_reason")}})
                content = data.get("message", {}).get("content")
                if not isinstance(content, str) or not content.strip():
                    error = ValueError("Ollama response has empty message.content")
                    content = ""
                else:
                    try:
                        result = schema.model_validate_json(content)
                        error = None
                    except (ValidationError, ValueError) as exc:
                        error = exc
                if error is not None:
                    # Output cut off at the token limit would be cut off again.
                    if data.get("done_reason") == "length":
                        break
                    request_body = self._repair_request(request_body, content, error)
                    continue
                self.usage["input_tokens"] += data.get("prompt_eval_count", 0)
                self.usage["output_tokens"] += data.get("eval_count", 0)
                self.usage["total_tokens"] += data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
                return result
            except LLMFatalError:
                raise
            except httpx.TimeoutException as exc:
                elapsed = time.monotonic() - request_started
                logger.warning("ollama_request_failure stage=%s summary_type=%s request_id=%s attempt=%d timeout_type=%s effective_read_timeout_seconds=%s request_elapsed_seconds=%.3f input_chars=%d estimated_input_tokens=%d",
                    stage, summary_type, request_id, attempt, type(exc).__name__,
                    effective_timeout, elapsed, input_chars, input_token_estimate)
                raise LLMFatalError(f"Ollama {type(exc).__name__} after {effective_timeout}s: {exc}") from exc
            except httpx.ConnectError as exc:
                raise LLMFatalError(f"Cannot connect to Ollama at {self._settings.ollama_base_url}") from exc
            except httpx.HTTPStatusError as exc:
                raise LLMFatalError(f"Ollama request failed ({exc.response.status_code}): {exc}") from exc
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                error = exc
        logger.warning("Unusable Ollama response for %s: %s", schema.__name__, error)
        raise LLMResponseError(f"Unusable Ollama response: {error}")
