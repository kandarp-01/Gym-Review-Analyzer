"""Resumable, serial A/B chatbot evaluation. Does not change production settings.

Retrieval precision/recall use the pipeline's own dimension/sentiment labels as the relevant set, and
claim support comes from the service's deterministic validator. Neither is a human judgement:
answer relevance and completeness are left blank in each row for a reviewer to score (0-2).
"""
import argparse
import json
import logging
import statistics
import time
from dataclasses import replace
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.analytics.chat_stats import unique_reviews
from app.config import get_settings
from app.main import create_app

# id, question, expected dimension, expected sentiment
PILOT = [
    ("overall_positive", "What do customers appreciate most?", None, "positive"),
    ("overall_negative", "What are the most common complaints?", None, "negative"),
    ("equipment", "How do customers feel about gym equipment?", "Equipment and Infrastructure", None),
    ("trainers", "What do customers say about trainers?", "Trainers and Staff Behaviour", None),
    ("cleanliness", "Are customers satisfied with cleanliness?", "Cleanliness and Hygiene", None),
    ("pricing", "What feedback exists about membership pricing?", "Pricing and Membership", None),
    ("crowd_waiting", "Are there complaints about crowding and waiting time?", "Crowd and Waiting Time", "negative"),
    ("training_quality", "What do customers think about training quality?", "Training Quality", None),
    ("group_classes", "What is the feedback about group classes?", "Group Classes and Activities", None),
    ("safety_maintenance", "What safety and maintenance issues are mentioned?", "Safety and Maintenance", "negative"),
]
ARMS = {"production": {"chat_retrieval_limit": 8, "chat_retrieval_score_threshold": 0.35},
        "experimental": {"chat_retrieval_limit": 20, "chat_retrieval_score_threshold": 0.20}}


def completed_keys(path: Path) -> set[tuple[str, str]]:
    found = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row.get("status") in {"success", "error"}:
                    found.add((row["question_id"], row["configuration_id"]))
            except (ValueError, KeyError, TypeError):
                continue
    return found


def ratio(part: int, whole: int) -> float | None:
    """None, never 1.0, when there was nothing to measure."""
    return round(part / whole, 3) if whole else None


def relevant_ids(analysis: dict, dimension: str | None, sentiment: str | None) -> set[str]:
    return {r["review_id"] for r in unique_reviews(analysis) if r.get("original_review") and any(
        (not dimension or m.get("name") == dimension) and (not sentiment or m.get("sentiment") == sentiment)
        for m in r.get("dimensions") or [])}


def score(analysis: dict, trace: dict, dimension: str | None, sentiment: str | None) -> dict:
    retrieved = trace.get("retrieved_ids", [])
    sent = set(trace.get("context_ids", []))
    checks = trace.get("claim_checks", [])
    cited = [rid for c in checks for rid in c["review_ids"]]
    known = {r["review_id"] for r in unique_reviews(analysis)}
    relevant = relevant_ids(analysis, dimension, sentiment)
    return {
        "retrieval_precision_proxy": ratio(len(relevant & set(retrieved)), len(retrieved)),
        "retrieval_recall_proxy": ratio(len(relevant & set(retrieved)), len(relevant)),
        "citation_id_exists_rate": ratio(sum(rid in known for rid in cited), len(cited)),
        "citation_in_context_rate": ratio(sum(rid in sent for rid in cited), len(cited)),
        "claim_support_rate": ratio(sum(c["supported"] for c in checks), len(checks)),
        "unsupported_claim_rate": ratio(sum(not c["supported"] for c in checks), len(checks)),
        "numeric_accuracy": ratio(sum(c["reason"] != "unsupported_number" for c in checks), len(checks)),
        "dimension_correct": None if dimension is None else dimension in trace.get("dimensions", []),
        "answer_relevance_manual": None,
        "answer_completeness_manual": None,
    }


def model_resident(settings) -> bool | None:
    try:
        models = httpx.get(f"{settings.ollama_base_url}/api/ps", timeout=4).json().get("models", [])
        return any(m.get("name") == settings.ollama_model for m in models)
    except (httpx.HTTPError, ValueError, AttributeError):
        return None


METRICS = ["retrieval_precision_proxy", "retrieval_recall_proxy", "citation_id_exists_rate", "citation_in_context_rate",
           "claim_support_rate", "unsupported_claim_rate", "numeric_accuracy", "dimension_correct",
           "answer_relevance_manual", "answer_completeness_manual"]


def mean(values: list) -> float | None:
    values = [float(v) for v in values if v is not None]
    return round(statistics.mean(values), 3) if values else None


def report(rows: list[dict]) -> str:
    def cell(value) -> str:
        return "n/a" if value is None else str(value)

    by_arm = {arm: [r for r in rows if r["configuration_id"] == arm] for arm in ARMS}
    lines = ["# Chat retrieval A/B report", "", "| Measure | production | experimental |", "|---|---|---|"]
    for name in METRICS:
        lines.append(f"| {name} | " + " | ".join(cell(mean([r['scores'][name] for r in by_arm[a]])) for a in ARMS) + " |")
    for label, pick in (("failure_rate", lambda rs: ratio(sum(r["status"] == "error" for r in rs), len(rs))),
                        ("median_latency_ms", lambda rs: statistics.median([r["api_ms"] for r in rs]) if rs else None),
                        ("cold_model_requests", lambda rs: sum(r["model_resident_before"] is False for r in rs))):
        lines.append(f"| {label} | " + " | ".join(cell(pick(by_arm[a])) for a in ARMS) + " |")
    lines += ["", "## Per question (also the per-dimension view)", "",
              "| Question | Arm | Ran | Status | Latency ms | In context | Supported claims | Precision | Recall |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["question_id"], r["configuration_id"])):
        lines.append(f"| {r['question_id']} | {r['configuration_id']} | {r['arm_order']} | {r['status']} | {r['api_ms']} | "
                     f"{len(r['trace'].get('context_ids', []))} | {cell(r['scores']['claim_support_rate'])} | "
                     f"{cell(r['scores']['retrieval_precision_proxy'])} | {cell(r['scores']['retrieval_recall_proxy'])} |")
    lines += ["", "## Recommendation", "",
              "Keep the production settings. Change them only after the manual relevance and completeness columns "
              "are scored and the experimental arm is better on those without more unsupported claims or unacceptable latency."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=None)
    parser.add_argument("--timeout", type=float, default=None, help="Optional per-request timeout override for the evaluation only")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    base = get_settings()
    if args.timeout is not None:
        base = replace(base, ollama_timeout=args.timeout)
    results_path = args.results or base.reports_dir / "chat_e2e_pilot_v2.jsonl"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    done = completed_keys(results_path)
    analysis = json.loads((base.processed_dir / "analysis.json").read_text(encoding="utf-8"))
    apps = {arm: create_app(replace(base, **config)) for arm, config in ARMS.items()}
    for index, (qid, question, dimension, sentiment) in enumerate(PILOT):
        order = list(ARMS) if index % 2 == 0 else list(reversed(ARMS))  # alternate which arm runs first
        for position, arm in enumerate(order, 1):
            if (qid, arm) in done:
                print("SKIP", qid, arm, flush=True)
                continue
            service = apps[arm].state.chat
            service.ensure_index(analysis)  # index and embedding load stay outside request latency
            trace: dict = {}
            original = type(service).answer.__get__(service)
            service.answer = lambda *a, _t=trace, _f=original: _f(*a, trace=_t)
            resident = model_resident(base)
            started = time.perf_counter()
            response = TestClient(apps[arm]).post("/api/chat/message", json={"session_id": f"eval-{qid}", "message": question})
            api_ms = round((time.perf_counter() - started) * 1000, 1)
            ok = response.status_code == 200
            row = {"question_id": qid, "question": question, "configuration_id": arm, "configuration": ARMS[arm],
                   "arm_order": position, "model_resident_before": resident, "status": "success" if ok else "error",
                   "api_ms": api_ms, "answer": response.json().get("answer") if ok else None,
                   "error": None if ok else response.text[:300], "trace": trace,
                   "scores": score(analysis, trace, dimension, sentiment)}
            # claim_checks hold generated text; this file is local evaluation output.
            with results_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            print("SAVED", qid, arm, row["status"], "api_ms", api_ms, flush=True)
    rows = [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    report_path = results_path.with_suffix(".md")
    report_path.write_text(report(rows), encoding="utf-8")
    print("RESULTS", results_path, "REPORT", report_path)


if __name__ == "__main__":
    main()
