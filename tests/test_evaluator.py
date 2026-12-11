from agentbench.evaluator import (
    evaluate_calls,
    pareto_frontier,
    parse_json_object,
    validate_arguments,
    wilson_interval,
)


def test_malformed_json_is_preserved_as_failure():
    parsed, error = parse_json_object('{"ok":')
    assert parsed is None
    assert error.startswith("MALFORMED_JSON")


def test_tool_arguments_validate_without_repair():
    schema = {
        "type": "object",
        "properties": {"count": {"type": "integer"}},
        "required": ["count"],
        "additionalProperties": False,
    }
    assert validate_arguments({"count": 2}, schema) == []
    assert validate_arguments({"count": "2"}, schema)


def test_calls_report_argument_mismatch():
    result = evaluate_calls(
        [{"name": "lookup", "arguments": {"id": 1}}], [{"name": "lookup", "arguments": {"id": "1"}}]
    )
    assert not result["correct"]
    assert result["failure"] == "INCORRECT_ARGUMENT_VALUE"


def test_wilson_interval_requires_observations():
    assert wilson_interval(0, 0) is None
    low, high = wilson_interval(95, 100)
    assert low < 0.95 < high


def test_pareto_frontier_removes_dominated_points():
    points = [
        {"id": "a", "accuracy": 0.9, "memory": 8},
        {"id": "b", "accuracy": 0.92, "memory": 6},
        {"id": "c", "accuracy": 0.8, "memory": 9},
    ]
    assert pareto_frontier(points, "accuracy", ["memory"]) == ["b"]
