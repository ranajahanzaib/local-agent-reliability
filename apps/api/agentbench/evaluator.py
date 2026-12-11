"""Deterministic tool-call evaluation primitives; never execute model-produced code."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

from jsonschema import Draft202012Validator


def parse_json_object(text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Parse strict JSON and retain errors instead of repairing malformed responses."""
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"MALFORMED_JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
    if not isinstance(value, dict):
        return None, "INVALID_OUTPUT: expected a JSON object"
    return value, None


def validate_arguments(arguments: Mapping[str, Any], schema: Mapping[str, Any]) -> list[str]:
    """Return sorted JSON Schema errors for arguments; no coercion or execution."""
    validator = Draft202012Validator(schema)
    return sorted(error.message for error in validator.iter_errors(dict(arguments)))


def evaluate_calls(
    expected: Sequence[Mapping[str, Any]], actual: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Compare ordered normalized calls exactly, preserving the raw call values."""
    expected_calls = [
        {"name": call.get("name"), "arguments": call.get("arguments", {})} for call in expected
    ]
    actual_calls = [
        {"name": call.get("name"), "arguments": call.get("arguments", {})} for call in actual
    ]
    if not actual_calls and expected_calls:
        failure = "MISSING_TOOL_CALL"
    elif actual_calls and not expected_calls:
        failure = "UNNECESSARY_TOOL_CALL"
    elif len(actual_calls) != len(expected_calls):
        failure = (
            "INCOMPLETE_PARALLEL_CALL"
            if len(actual_calls) < len(expected_calls)
            else "DUPLICATE_TOOL_CALL"
        )
    elif actual_calls != expected_calls:
        names = [call["name"] for call in actual_calls]
        expected_names = [call["name"] for call in expected_calls]
        failure = "WRONG_TOOL" if names != expected_names else "INCORRECT_ARGUMENT_VALUE"
    else:
        failure = None
    return {
        "correct": failure is None,
        "failure": failure,
        "expected": expected_calls,
        "actual": actual_calls,
    }


def wilson_interval(
    successes: int, trials: int, confidence_z: float = 1.959963984540054
) -> tuple[float, float] | None:
    """Wilson score interval for a binomial proportion; None for zero observations."""
    if trials <= 0 or successes < 0 or successes > trials:
        return None
    p = successes / trials
    z2 = confidence_z**2
    denominator = 1 + z2 / trials
    center = (p + z2 / (2 * trials)) / denominator
    margin = confidence_z * math.sqrt(p * (1 - p) / trials + z2 / (4 * trials**2)) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def pareto_frontier(
    points: Sequence[Mapping[str, Any]], maximize: str, minimize: Sequence[str]
) -> list[str]:
    """Return IDs of non-dominated points with explicit objective directions."""
    frontier: list[str] = []
    for candidate in points:
        candidate_id = str(candidate["id"])
        dominated = False
        for other in points:
            if other is candidate:
                continue
            no_worse = other[maximize] >= candidate[maximize] and all(
                other[key] <= candidate[key] for key in minimize
            )
            strictly_better = other[maximize] > candidate[maximize] or any(
                other[key] < candidate[key] for key in minimize
            )
            if no_worse and strictly_better:
                dominated = True
                break
        if not dominated:
            frontier.append(candidate_id)
    return frontier
