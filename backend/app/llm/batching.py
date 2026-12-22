"""Cached, batched execution of per-review LLM tasks."""

import hashlib
import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

from app.exceptions import LLMResponseError


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    @staticmethod
    def key(*parts: Any) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def get(self, key: str) -> Any:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT value FROM cache WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, value: Any) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO cache VALUES (?, ?)",
                       (key, json.dumps(value, ensure_ascii=False)))


def run_batched(
    items: dict[str, Any],
    call: Callable[[dict[str, Any]], dict[str, Any]],
    *,
    cache: Cache,
    cache_key: Callable[[Any], str],
    batch_size: int,
    progress: Callable[[int, int], None],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Return (results, failures), both keyed like `items`.

    `call` gets a batch and returns only the items it got a valid answer for. Unanswered items
    are retried in smaller batches; one that still fails on its own is recorded as a failure.
    """
    results, failures, todo = {}, {}, []
    for item_id, item in items.items():
        hit = cache.get(cache_key(item))
        if hit is None:
            todo.append(item_id)
        else:
            results[item_id] = hit
    queue = [todo[i:i + batch_size] for i in range(0, len(todo), batch_size)]
    while queue:
        progress(len(results) + len(failures), len(items))
        batch = queue.pop(0)
        error = "The model returned no valid result for this review."
        try:
            answered = call({i: items[i] for i in batch})
        except LLMResponseError as exc:
            answered, error = {}, str(exc)
        for item_id, value in answered.items():
            cache.put(cache_key(items[item_id]), value)
            results[item_id] = value
        missing = [i for i in batch if i not in answered]
        if not missing:
            continue
        if len(batch) == 1:
            failures[batch[0]] = error
        elif len(missing) == len(batch):
            middle = len(batch) // 2
            queue[:0] = [batch[:middle], batch[middle:]]
        else:
            queue.insert(0, missing)
    progress(len(items), len(items))
    return results, failures


def grounded(evidence: str, text: str) -> bool:
    def squash(s: str) -> str:
        return " ".join(s.casefold().split())

    needle = squash(evidence).strip(" .!?,;:\"'…")
    return bool(needle) and needle in squash(text)
