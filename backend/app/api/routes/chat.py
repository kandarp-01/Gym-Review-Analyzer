"""Review intelligence chat endpoints."""
import json

from fastapi import APIRouter, HTTPException, Request
from pydantic import (BaseModel, ConfigDict, Field, StrictFloat, StrictInt, ValidationError,
                      field_validator)

from app.services.chat_retrieval import EMBEDDING_MODEL

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list, max_length=8)

    @field_validator("session_id", "message")
    @classmethod
    def nonblank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("history")
    @classmethod
    def safe_history(cls, value: list[dict]) -> list[dict]:
        normalized = []
        for item in value:
            if not isinstance(item, dict) or set(item) - {"role", "content"}:
                raise ValueError("history entries must contain only role and content")
            role, content = item.get("role"), item.get("content")
            if role not in {"user", "assistant"} or not isinstance(content, str) or not content.strip() or len(content) > 2000:
                raise ValueError("invalid history entry")
            normalized.append({"role": role, "content": content.strip()})
        return normalized


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    answer: str
    response_type: str | None = None
    statistics: dict
    suggested_questions: list[str]
    status: str


# The shapes chat relies on, so a damaged file is a clear 409 rather than a 500. Extra fields are ignored.
class _Label(BaseModel):
    name: str
    sentiment: str | None = None
    evidence: str | None = None


class _Review(BaseModel):
    review_id: str | None = None
    original_review: str | None = None
    reviewer_name: str | None = None
    review_date: str | None = None
    rating: StrictInt | StrictFloat | None = None
    dimensions: list[_Label] = []


class _Point(BaseModel):
    text: str = ""
    review_ids: list[str] = []


class _Dimension(BaseModel):
    name: str
    distribution: dict[str, StrictInt] = {}
    summary: str | dict[str, str | list[_Point]] | None = None


class _Completeness(BaseModel):
    status: str | None = None


class _Analysis(BaseModel):
    completeness: _Completeness = _Completeness()
    reviews: list[_Review] = []
    dimensions: list[_Dimension] = []
    report: dict[str, str | list[_Point]] | None = None


def _analysis(request: Request) -> dict:
    path = request.app.state.analysis.settings.processed_dir / "analysis.json"
    if not path.is_file():
        raise HTTPException(status_code=409, detail="Analysis is not available yet.")
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=409, detail="Analysis data is unavailable or malformed.") from exc
    try:
        _Analysis.model_validate(result)
    except ValidationError as exc:
        raise HTTPException(status_code=409, detail="Analysis data is unavailable or malformed.") from exc
    if result.get("completeness", {}).get("status") not in {"complete", "partial"}:
        raise HTTPException(status_code=409, detail="Analysis is incomplete.")
    return result


@router.get("/status")
def status(request: Request) -> dict:
    chat = request.app.state.chat
    try:
        _analysis(request)
        analysis_available = True
    except HTTPException:
        analysis_available = False
    index_exists = (chat.index_dir / "reviews.faiss").is_file() and (chat.index_dir / "manifest.json").is_file()
    connected, model_available = chat.ollama_health()
    semantic = chat._index is not None
    if not analysis_available:
        state = "unavailable"
    elif connected and model_available and (semantic or chat._semantic_failed_at is None):
        state = "ready"
    else:
        state = "degraded"
    return {
        "analysis_available": analysis_available,
        "index_exists": index_exists,
        "index_ready": semantic,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_model_ready": chat._embedding_model is not None,
        "retrieval_mode": chat.retrieval_mode,
        "retrieval_initialized": chat._fingerprint is not None,
        "ollama_connected": connected,
        "generation_model": chat.settings.ollama_model,
        "generation_model_available": model_available,
        "state": state,
        "ready": analysis_available and connected and model_available,
    }


@router.get("/suggestions")
def suggestions(request: Request) -> dict:
    data = _analysis(request)
    available = [d["name"] for d in data.get("dimensions", []) if d.get("review_count")]
    return {"suggestions": ["What do customers appreciate most?", "What are the main complaints?", *[f"How is {name.lower()}?" for name in available[:4]]]}


@router.post("/message", response_model=ChatResponse)
def message(body: ChatRequest, request: Request) -> dict:
    try:
        result = request.app.state.chat.answer(_analysis(request), body.message.strip(), body.history)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"session_id": body.session_id, **result}
