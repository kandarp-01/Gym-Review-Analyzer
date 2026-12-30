"""Replay one local Ollama capture without modifying it."""
import argparse
import copy
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import httpx
from pydantic import ValidationError


def output_composition(parsed, response_type="DimensionSummary"):
    from difflib import SequenceMatcher
    from app.schemas.analysis import DimensionSummary

    if response_type != "DimensionSummary":
        return None
    model = DimensionSummary.model_validate(parsed)
    summary = model.summary
    rows = []
    per_category = {}
    all_ids = []
    for category in ("appreciated", "complaints", "observations", "patterns"):
        points = getattr(model, category)
        texts = [point.text for point in points]
        point_ids = [list(point.review_ids) for point in points]
        lengths = [len(text) for text in texts]
        citations_per_point = [len(ids) for ids in point_ids]
        all_ids.extend(item for ids in point_ids for item in ids)
        per_category[category] = {
            "point_count": len(points), "point_text_chars": sum(lengths),
            "point_text_length_min": min(lengths, default=0),
            "point_text_length_max": max(lengths, default=0),
            "point_text_length_avg": round(sum(lengths) / len(lengths), 2) if lengths else 0,
            "citation_references": sum(citations_per_point),
            "citations_per_point_min": min(citations_per_point, default=0),
            "citations_per_point_max": max(citations_per_point, default=0),
            "citations_per_point_avg": round(sum(citations_per_point) / len(citations_per_point), 2) if points else 0,
            "empty": not points,
        }
        for index, point in enumerate(points, start=1):
            rows.append({"location": f"{category}[{index}]", "category": category,
                         "text": point.text, "normalized": re.sub(r"\s+", " ", point.text).strip().casefold(),
                         "ids": set(point.review_ids), "citation_count": len(point.review_ids),
                         "text_chars": len(point.text)})

    groups = {}
    for row in rows:
        if row["normalized"]:
            groups.setdefault(row["normalized"], []).append(row)
    same_category, cross_category = [], []
    duplicate_occurrences = 0
    for points in groups.values():
        if len(points) < 2:
            continue
        duplicate_occurrences += len(points) - 1
        categories = {point["category"] for point in points}
        shared = set.intersection(*(point["ids"] for point in points))
        union = set.union(*(point["ids"] for point in points))
        detail = {"point_count": len(points), "locations": [p["location"] for p in points],
                  "citation_counts": [p["citation_count"] for p in points],
                  "citation_intersection_count": len(shared), "citation_union_count": len(union),
                  "citation_sets_identical": all(p["ids"] == points[0]["ids"] for p in points[1:]),
                  "duplicate_occurrence_text_chars": sum(p["text_chars"] for p in points[1:])}
        if any(sum(p["category"] == category for p in points) > 1 for category in categories):
            same_category.append(detail)
        if len(categories) > 1:
            cross_category.append(detail)

    similarity_candidates = []
    summary_normalized = re.sub(r"\s+", " ", summary).strip().casefold()
    for row in rows:
        if summary_normalized and row["normalized"]:
            similarity = SequenceMatcher(None, summary_normalized, row["normalized"]).ratio()
            if similarity >= 0.55:
                similarity_candidates.append({"location": row["location"],
                                              "similarity": round(similarity, 3),
                                              "status": "unverified_candidate"})

    citations = [len(point.review_ids) for category in
                 (model.appreciated, model.complaints, model.observations, model.patterns) for point in category]
    return {
         "total_response_chars": len(json.dumps(model.model_dump(by_alias=True), ensure_ascii=False)),
        "summary_chars": len(summary), "total_points": len(rows), "categories": per_category,
        "point_text_chars": sum(row["text_chars"] for row in rows),
        "point_text_length_min": min((row["text_chars"] for row in rows), default=0),
        "point_text_length_max": max((row["text_chars"] for row in rows), default=0),
        "point_text_length_avg": round(sum(row["text_chars"] for row in rows) / len(rows), 2) if rows else 0,
        "citation_references": sum(citations), "unique_citation_ids": len(set(all_ids)),
        "citations_per_point_min": min(citations, default=0),
        "citations_per_point_max": max(citations, default=0),
        "citations_per_point_avg": round(sum(citations) / len(citations), 2) if citations else 0,
        "points_exceeding_15_citations": sum(count > 15 for count in citations),
        "exact_duplicate_occurrences": duplicate_occurrences,
        "exact_duplicate_groups_within_categories": same_category,
        "exact_duplicate_groups_across_categories": cross_category,
        "summary_point_similarity_candidates": similarity_candidates,
    }


def diagnose_saved_response(response_path, response_type=None):
    """Analyze a previously saved raw Ollama HTTP response body; never makes requests."""
    response_body = Path(response_path).read_bytes()
    envelope = json.loads(response_body)
    content = envelope["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("Ollama message.content is not a string")
    return analyze_response_content(content, response_type)


def validate_response(parsed, response_type):
    """Validate using the identified existing schema; never guess when unknown."""
    from app.schemas.analysis import DimensionSummary, OverallReport

    schemas = {"DimensionSummary": DimensionSummary, "OverallReport": OverallReport}
    schema = schemas.get(response_type)
    if schema is None:
        return {"status": "not_run_unknown_response_type", "diagnostics": None}

    try:
        schema.model_validate(parsed)
        return {"status": "passed", "diagnostics": {"error_count": 0, "errors": []}}
    except ValidationError as exc:
        safe_errors = []
        for error in exc.errors(include_url=False, include_context=True, include_input=False):
            context = error.get("ctx") or {}
            constraint = {key: context[key] for key in ("max_length", "min_length", "max_items", "min_items")
                          if key in context}
            safe_errors.append({
                "type": error["type"],
                "location": list(error["loc"]),
                "expected_constraint": constraint or None,
            })
        return {"status": "failed", "diagnostics": {"error_count": exc.error_count(), "errors": safe_errors}}


def analyze_response_content(content, response_type=None):
    """Separate JSON syntax status from Pydantic schema status."""
    try:
        parsed = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return {"valid_json": False, "pydantic_validation": "not_run_invalid_json",
                "validation_diagnostics": None, "output_composition": None}

    validation = validate_response(parsed, response_type)
    composition = output_composition(parsed, response_type) if validation["status"] == "passed" else None
    if composition is not None:
        composition["total_response_chars"] = len(content)
    return {"valid_json": True, "pydantic_validation": validation["status"],
            "validation_diagnostics": validation["diagnostics"], "output_composition": composition}


def response_type_from_request(request, stage=None):
    """Identify supported response model from stage first, then captured schema fields."""
    if stage == "OverallReport":
        return "OverallReport"
    if stage == "DimensionSummary":
        return "DimensionSummary"
    fields = set(request.get("format", {}).get("properties", {}))
    overall = {"perception", "strengths", "weaknesses", "frequent_complaints",
               "improvement_areas", "satisfaction_patterns", "recommendations"}
    dimension = {"summary", "appreciated", "complaints", "observations", "patterns"}
    if overall.issubset(fields):
        return "OverallReport"
    if dimension.issubset(fields):
        return "DimensionSummary"
    return None


def save_response_body(path, body):
    """Persist exact response bytes with owner-only file and directory permissions."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        path.parent.chmod(0o700)
    except OSError:
        pass
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as output:
        output.write(body)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def request_with_current_prompt(captured_request, prompt_name):
    """Copy a capture and replace only the system message, if the prompt exists."""
    from app.summarization import prompts

    prompt = getattr(prompts, prompt_name.upper(), None)
    if not isinstance(prompt, str):
        print(f"Warning: current prompt '{prompt_name}' could not be loaded; using captured prompt.", file=sys.stderr)
        return copy.deepcopy(captured_request), False
    request = copy.deepcopy(captured_request)
    for message in request.get("messages", []):
        if message.get("role") == "system":
            message["content"] = prompt
            return request, True
    print("Warning: captured request has no system message; using captured request unchanged.", file=sys.stderr)
    return request, False


def request_with_current_schema(captured_request):
    """Copy a capture and replace only its format with the current response schema."""
    try:
        from app.schemas.analysis import DimensionSummary
        schema = DimensionSummary.model_json_schema()
    except Exception as exc:
        print(f"Warning: current DimensionSummary schema could not be loaded ({type(exc).__name__}); "
              "using captured schema.", file=sys.stderr)
        return copy.deepcopy(captured_request), False
    request = copy.deepcopy(captured_request)
    request["format"] = schema
    return request, True


def capture_request(request_body, *, summary_type, stage, model):
    """Use the application's explicit opt-in request capture and return its path."""
    if os.getenv("OLLAMA_CAPTURE_REQUEST") != "1":
        return None
    from app.llm import service

    request_id = uuid.uuid4().hex
    service._capture_request(request_body, request_id=request_id, summary_type=summary_type,
                             stage=stage, model=model)
    return Path(service.__file__).resolve().parents[2] / "diagnostics" / "ollama" / f"ollama-{request_id}.json"


def diagnose_capture(capture_path):
    """Run only the existing duplicate diagnostic against captured merge inputs."""
    from app.schemas.analysis import DimensionSummary
    from app.summarization.summarizer import _diagnose_duplicate_points

    record = json.loads(Path(capture_path).read_text(encoding="utf-8"))
    if record.get("summary_type") != "merge":
        raise ValueError("capture is not a merge request")
    user_message = next((message.get("content", "") for message in record["request"].get("messages", [])
                         if message.get("role") == "user"), None)
    if user_message is None:
        raise ValueError("capture has no user message")
    payload = json.loads(user_message)
    partials = [DimensionSummary.model_validate(item) for item in payload.get("data", [])]
    return _diagnose_duplicate_points(partials)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("capture", type=Path, nargs="?",
                        help="captured request JSON (required for replay or input diagnostics)")
    parser.add_argument("--validate", action="store_true", help="validate DimensionSummary output")
    parser.add_argument("--num-predict", type=int, help="override options.num_predict for this replay only")
    parser.add_argument("--use-current-prompt", choices=("merge",),
                        help="replace only the captured system message with the current prompt")
    parser.add_argument("--use-current-schema", action="store_true",
                        help="replace only the captured format schema with current DimensionSummary JSON Schema")
    parser.add_argument("--diagnose-duplicates", action="store_true",
                        help="analyze captured merge inputs only; do not contact Ollama")
    parser.add_argument("--save-response", type=Path,
                        help="save exact Ollama HTTP response bytes to this local file")
    parser.add_argument("--analyze-response", type=Path,
                        help="analyze a previously saved Ollama response without making a request")
    parser.add_argument("--response-type", choices=("DimensionSummary", "OverallReport"),
                        help="schema for --analyze-response; omitted means validation is not performed")
    args = parser.parse_args()
    if args.diagnose_duplicates:
        print(json.dumps(diagnose_capture(args.capture), indent=2))
        return
    if args.analyze_response:
        print(json.dumps(diagnose_saved_response(args.analyze_response, args.response_type), indent=2))
        return
    if args.capture is None:
        parser.error("capture is required unless --analyze-response is supplied")
    if args.save_response and args.save_response.exists():
        parser.error(f"response output already exists; choose a new path: {args.save_response}")
    record = json.loads(args.capture.read_text(encoding="utf-8"))
    captured_request = record["request"]
    prompt_source = "original"
    if args.use_current_prompt:
        request, replaced = request_with_current_prompt(captured_request, args.use_current_prompt)
        if replaced:
            prompt_source = f"current:{args.use_current_prompt}"
    else:
        request = copy.deepcopy(captured_request)
    schema_source = "original"
    if args.use_current_schema:
        request, replaced = request_with_current_schema(request)
        if replaced:
            schema_source = "current:DimensionSummary"
    if args.num_predict is not None:
        if args.num_predict < 1:
            parser.error("--num-predict must be a positive integer")
        request["options"]["num_predict"] = args.num_predict
    options = request.get("options", {})
    messages = request.get("messages", [])
    system_chars = sum(len(m.get("content", "")) for m in messages if m.get("role") == "system")
    user_chars = sum(len(m.get("content", "")) for m in messages if m.get("role") == "user")
    started = time.perf_counter()
    request_capture_path = capture_request(request, summary_type="merge", stage="DimensionSummary",
                                           model=request.get("model", "unknown"))
    try:
        with httpx.Client(timeout=600) as client:
            response = client.post("http://localhost:11434/api/chat", json=request)
        if args.save_response:
            save_response_body(args.save_response, response.content)
        elapsed = time.perf_counter() - started
        response.raise_for_status()
        data = response.json()
        content = data.get("message", {}).get("content", "")
        response_type = response_type_from_request(request, record.get("stage"))
        response_diagnostics = analyze_response_content(content, response_type)
        print(json.dumps({
            "response_saved_to": str(args.save_response) if args.save_response else None,
            "request_saved_to": str(request_capture_path) if request_capture_path else None,
            "prompt_source": prompt_source,
            "schema_source": schema_source,
            "system_prompt_chars": system_chars,
            "user_input_chars": user_chars,
            "effective_generation_settings": {key: options.get(key) for key in
                ("temperature", "num_ctx", "num_predict", "num_parallel")},
            "done": data.get("done"), "done_reason": data.get("done_reason"),
            "eval_count": data.get("eval_count"), "eval_duration": data.get("eval_duration"),
            "prompt_eval_count": data.get("prompt_eval_count"),
            "prompt_eval_duration": data.get("prompt_eval_duration"),
            "total_seconds": elapsed, "valid_json": response_diagnostics["valid_json"],
            "pydantic_validation": response_diagnostics["pydantic_validation"],
            "validation_diagnostics": response_diagnostics["validation_diagnostics"],
            "output_composition": response_diagnostics["output_composition"],
            "eval_tokens_per_second": (data["eval_count"] * 1e9 / data["eval_duration"]
                if data.get("eval_count") and data.get("eval_duration") else None),
        }, indent=2))
    finally:
        pass


if __name__ == "__main__":
    main()
