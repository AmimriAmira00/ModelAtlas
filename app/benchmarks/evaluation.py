"""Deterministic, non-executing benchmark evaluators and aggregate metrics."""
from __future__ import annotations

import json
from typing import Any

from app.core.enums import BenchmarkEvaluation


def _type_matches(value: Any, expected: str) -> bool:
    return {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
        "null": value is None,
    }.get(expected, True)


def _matches_schema(value: Any, schema: Any) -> bool:
    """Small JSON Schema subset; validates data only and never executes code."""
    if not isinstance(schema, dict):
        return True
    expected_type = schema.get("type")
    if expected_type and not _type_matches(value, expected_type):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        if any(key not in value for key in schema.get("required", [])):
            return False
        properties = schema.get("properties", {})
        for key, child_schema in properties.items():
            if key in value and not _matches_schema(value[key], child_schema):
                return False
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        if any(not _matches_schema(item, schema["items"]) for item in value):
            return False
    return True


def _f1(precision: float, recall: float) -> float:
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def evaluate_response(
    method: BenchmarkEvaluation,
    expected: Any,
    response_text: str,
    evaluation_config: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], Any]:
    config = evaluation_config or {}
    parsed: Any = None
    valid_json = False
    try:
        parsed = json.loads(response_text)
        valid_json = True
    except (ValueError, TypeError):
        pass

    if method == BenchmarkEvaluation.CLASSIFICATION:
        expected_label = str(expected).strip().casefold()
        predicted = response_text.strip().casefold()
        correct = predicted == expected_label
        return {
            "correct": correct, "accuracy": float(correct),
            "expected_label": expected_label, "predicted_label": predicted,
        }, parsed

    if method == BenchmarkEvaluation.STRUCTURED_JSON:
        exact = valid_json and parsed == expected
        schema = config.get("json_schema")
        schema_valid = valid_json and (_matches_schema(parsed, schema) if schema else isinstance(parsed, (dict, list)))
        return {
            "correct": bool(exact and schema_valid),
            "exact_match": float(exact),
            "json_valid": float(valid_json),
            "schema_compliance": float(schema_valid),
        }, parsed

    if method == BenchmarkEvaluation.INFORMATION_EXTRACTION:
        target = expected if isinstance(expected, dict) else {}
        actual = parsed if valid_json and isinstance(parsed, dict) else {}
        expected_pairs = {(str(k), json.dumps(v, sort_keys=True, ensure_ascii=False, default=str)) for k, v in target.items()}
        actual_pairs = {(str(k), json.dumps(v, sort_keys=True, ensure_ascii=False, default=str)) for k, v in actual.items()}
        true_positive = len(expected_pairs & actual_pairs)
        false_positive = len(actual_pairs - expected_pairs)
        false_negative = len(expected_pairs - actual_pairs)
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        return {
            "correct": expected_pairs == actual_pairs,
            "exact_match": float(expected_pairs == actual_pairs),
            "json_valid": float(valid_json),
            "precision": precision, "recall": recall, "f1": _f1(precision, recall),
            "true_positive": true_positive, "false_positive": false_positive,
            "false_negative": false_negative,
        }, parsed

    # Safe code correctness checks are strictly text comparisons/substrings. They do not
    # import, compile, evaluate, run, or invoke generated/submitted code.
    expected_text = expected if isinstance(expected, str) else str(expected.get("exact_match", ""))
    required = config.get("required_substrings", [])
    forbidden = config.get("forbidden_substrings", [])
    if isinstance(expected, dict):
        required = expected.get("required_substrings", required)
        forbidden = expected.get("forbidden_substrings", forbidden)
        expected_text = expected.get("exact_match", expected_text)
    checks = all(str(part) in response_text for part in required) and not any(
        str(part) in response_text for part in forbidden
    )
    exact = bool(expected_text) and response_text.strip() == str(expected_text).strip()
    correct = bool(checks and (exact if expected_text else True))
    return {
        "correct": correct, "exact_match": float(exact),
        "safe_checks_passed": float(checks),
    }, None


def aggregate_results(rows: list[dict[str, Any]], planned_samples: int) -> dict[str, Any]:
    """Aggregate successful evaluation separately from execution failures."""
    successes = [r for r in rows if r["status"] == "success"]
    failures = len(rows) - len(successes)
    total = planned_samples or 1
    metric_names = (
        "accuracy", "exact_match", "json_valid", "schema_compliance",
        "precision", "recall", "f1", "safe_checks_passed",
    )
    metrics: dict[str, float | None] = {}
    for name in metric_names:
        values = [float(r["metrics"][name]) for r in successes if r["metrics"].get(name) is not None]
        metrics[name] = sum(values) / len(values) if values else None
    if successes and all("expected_label" in r["metrics"] for r in successes):
        labels = {r["metrics"]["expected_label"] for r in successes} | {
            r["metrics"]["predicted_label"] for r in successes
        }
        precisions, recalls, f1s = [], [], []
        for label in labels:
            tp = sum(r["metrics"]["expected_label"] == label and r["metrics"]["predicted_label"] == label for r in successes)
            fp = sum(r["metrics"]["expected_label"] != label and r["metrics"]["predicted_label"] == label for r in successes)
            fn = sum(r["metrics"]["expected_label"] == label and r["metrics"]["predicted_label"] != label for r in successes)
            precision = tp / (tp + fp) if tp + fp else 0.0
            recall = tp / (tp + fn) if tp + fn else 0.0
            precisions.append(precision)
            recalls.append(recall)
            f1s.append(_f1(precision, recall))
        metrics["precision"] = sum(precisions) / len(precisions) if precisions else None
        metrics["recall"] = sum(recalls) / len(recalls) if recalls else None
        metrics["f1"] = sum(f1s) / len(f1s) if f1s else None
    latencies = [float(r["latency_ms"]) for r in successes if r.get("latency_ms") is not None]
    costs = [float(r["estimated_cost_usd"]) for r in rows if r.get("estimated_cost_usd") is not None]
    input_tokens = [int(r["input_tokens"]) for r in successes if r.get("input_tokens") is not None]
    output_tokens = [int(r["output_tokens"]) for r in successes if r.get("output_tokens") is not None]
    return {
        **metrics,
        "mean_latency_ms": sum(latencies) / len(latencies) if latencies else None,
        "mean_input_tokens": sum(input_tokens) / len(input_tokens) if input_tokens else None,
        "mean_output_tokens": sum(output_tokens) / len(output_tokens) if output_tokens else None,
        "estimated_cost_usd": sum(costs) if costs else None,
        "execution_failures": failures,
        "failure_rate": failures / total,
        "successful_samples": len(successes),
        "planned_samples": planned_samples,
    }
