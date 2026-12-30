"""Serial Qwen token-budget benchmark with per-stage chat timing."""
import argparse
import json
import logging
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import get_settings
from app.services.chat_service import ChatService
from evaluate_chat_e2e import model_resident

QUESTIONS = [
    ("appreciation", "What do customers appreciate most?"),
    ("complaints", "What are the biggest complaints?"),
    ("trainers", "What do customers think about trainers?"),
    ("overall", "How is the gym performing overall?"),
    ("priorities", "What improvements should the gym prioritize?"),
]
BUDGETS = [3072, 256, 384, 512]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=None)
    parser.add_argument("--keep-model-loaded", action="store_true", help="Skip the keep_alive=0 eviction")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    base = get_settings()
    results = args.results or base.reports_dir / f"chat_latency_{datetime.now():%Y-%m-%d_%H%M}.jsonl"
    if results.exists():
        raise SystemExit(f"Refusing to overwrite benchmark results: {results}")
    results.parent.mkdir(parents=True, exist_ok=True)
    analysis = json.loads((base.processed_dir / "analysis.json").read_text(encoding="utf-8"))

    service = ChatService(base)
    started = time.perf_counter()
    if not service.ensure_index(analysis):
        raise SystemExit("Semantic index unavailable; refusing to benchmark a different retrieval path.")
    index_ms = round((time.perf_counter() - started) * 1000, 1)
    if not args.keep_model_loaded:
        try:
            httpx.post(f"{base.ollama_base_url}/api/generate", timeout=base.ollama_timeout,
                       json={"model": base.ollama_model, "keep_alive": 0}).raise_for_status()
            time.sleep(2)
        except httpx.HTTPError as exc:
            logging.warning("Could not evict the model: %s", type(exc).__name__)

    def write(row: dict) -> None:
        with results.open("a", encoding="utf-8") as out:
            out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    write({"record_type": "metadata", "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
           "model": base.ollama_model, "num_ctx": base.ollama_num_ctx, "keep_alive": base.ollama_keep_alive,
           "index_init_ms": index_ms})
    for budget in BUDGETS:
        service.settings = replace(base, chat_num_predict=budget)
        for question_id, question in QUESTIONS:
            trace: dict = {}
            resident = model_resident(base)
            answer, error = None, None
            try:
                answer = service.answer(analysis, question, [], trace=trace)["answer"]
            except RuntimeError as exc:
                error = str(exc)
            write({"record_type": "measurement", "question_id": question_id, "num_predict": budget,
                   "model_resident_before": resident, "answer": answer, "error": error, "trace": trace})
            # Ollama durations inside trace.ollama are nanoseconds, one entry per attempt.
            print(json.dumps({"saved": question_id, "num_predict": budget, "total_ms": trace.get("total_ms"),
                              "stages_ms": trace.get("timings_ms"), "attempts": len(trace.get("ollama") or [])}), flush=True)
    print("RESULTS", results)


if __name__ == "__main__":
    main()
