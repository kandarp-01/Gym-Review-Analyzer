"""BM25 lexical ranking and crash-safe persistence for the FAISS review index."""
import hashlib
import json
import logging
import math
import os
from collections import Counter

from app.services.chat_text import terms

logger = logging.getLogger(__name__)
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
FORMAT_VERSION = 2


def bm25_rank(query: str, docs: list[dict], k1: float = 1.5, b: float = 0.75) -> list[tuple[dict, float]]:
    """Docs sharing at least one query term, best first."""
    wanted = set(terms(query))
    if not wanted or not docs:
        return []
    tokenized = [terms(d["page_content"]) for d in docs]
    average = sum(map(len, tokenized)) / len(docs) or 1
    frequency = Counter(t for tokens in tokenized for t in set(tokens) & wanted)
    scored = []
    for doc, tokens in zip(docs, tokenized):
        counts = Counter(tokens)
        score = sum(
            math.log(1 + (len(docs) - frequency[t] + 0.5) / (frequency[t] + 0.5))
            * counts[t] * (k1 + 1) / (counts[t] + k1 * (1 - b + b * len(tokens) / average))
            for t in wanted if counts[t])
        if score:
            scored.append((doc, score))
    return sorted(scored, key=lambda item: -item[1])


def expected_manifest(fingerprint: str, count: int) -> dict:
    try:
        from importlib.metadata import version
        library = version("sentence-transformers")
    except Exception:
        library = None
    return {"format_version": FORMAT_VERSION, "fingerprint": fingerprint, "count": count,
            "embedding_model": EMBEDDING_MODEL, "embedding_library_version": library,
            "index_type": "IndexFlatIP", "metric": "inner_product", "normalized": True}


def load_index(faiss, directory, expected: dict) -> tuple[object | None, str]:
    """Return (index, "") or (None, why it must be rebuilt)."""
    manifest_path, index_path = directory / "manifest.json", directory / "reviews.faiss"
    if not manifest_path.is_file() or not index_path.is_file():
        return None, "missing"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        stale = [key for key, value in expected.items() if manifest.get(key) != value]
        if stale:
            return None, "stale:" + ",".join(stale)
        if manifest.get("index_sha256") != hashlib.sha256(index_path.read_bytes()).hexdigest():
            return None, "index_does_not_match_manifest"
        index = faiss.read_index(str(index_path))
        if index.ntotal != expected["count"] or index.d != manifest.get("dimension"):
            return None, "index_shape_mismatch"
        return index, ""
    except Exception as exc:
        return None, f"unreadable:{type(exc).__name__}"


def save_index(faiss, directory, index, expected: dict) -> None:
    """Temp files then atomic renames. An interrupted save fails the checksum and rebuilds."""
    directory.mkdir(parents=True, exist_ok=True)
    index_temp, manifest_temp = directory / "reviews.faiss.tmp", directory / "manifest.json.tmp"
    try:
        faiss.write_index(index, str(index_temp))
        if faiss.read_index(str(index_temp)).ntotal != expected["count"]:
            raise ValueError("written index failed verification")
        manifest = expected | {"dimension": index.d, "index_sha256": hashlib.sha256(index_temp.read_bytes()).hexdigest()}
        manifest_temp.write_text(json.dumps(manifest), encoding="utf-8")
        os.replace(index_temp, directory / "reviews.faiss")
        os.replace(manifest_temp, directory / "manifest.json")
    finally:
        index_temp.unlink(missing_ok=True)
        manifest_temp.unlink(missing_ok=True)
