import json
from pathlib import Path

import pytest
from agentbench.benchmark import (
    BenchmarkTask,
    ExecutionConfig,
    ExperimentConfig,
    evaluate_task,
    load_config,
    load_jsonl,
    run_experiment,
    select_tasks,
    summarize,
    validate_task_tools,
)
from agentbench.runtime import InferenceResult


def task_line(task_id: str) -> str:
    return json.dumps(
        {
            "id": task_id,
            "category": "single_tool_call",
            "messages": [{"role": "user", "content": "add 2 and 3"}],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "add",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "left": {"type": "integer"},
                                "right": {"type": "integer"},
                            },
                            "required": ["left", "right"],
                            "additionalProperties": False,
                        },
                    },
                }
            ],
            "expected_tool_calls": [{"name": "add", "arguments": {"left": 2, "right": 3}}],
        }
    )


def test_jsonl_validation_checks_schema_ids_and_checksum(tmp_path: Path):
    source = tmp_path / "tasks.jsonl"
    source.write_text(task_line("a") + "\n" + task_line("b") + "\n")
    tasks, checksum = load_jsonl(source)
    assert [task.id for task in tasks] == ["a", "b"]
    assert len(checksum) == 64
    source.write_text(task_line("a") + "\n" + task_line("a") + "\n")
    with pytest.raises(ValueError, match="Duplicate task id"):
        load_jsonl(source)


def test_expected_calls_must_match_declared_tools():
    raw = json.loads(task_line("a"))
    raw["expected_tool_calls"][0]["name"] = "missing"
    with pytest.raises(ValueError, match="not defined"):
        validate_task_tools(BenchmarkTask.model_validate(raw))


def test_task_subset_is_seeded_and_respects_requested_order(tmp_path: Path):
    source = tmp_path / "tasks.jsonl"
    source.write_text("\n".join(task_line(x) for x in ("a", "b", "c")))
    tasks, _ = load_jsonl(source)
    assert select_tasks(tasks, ExecutionConfig(task_limit=2)) == select_tasks(
        tasks, ExecutionConfig(task_limit=2)
    )
    assert len(select_tasks(tasks, ExecutionConfig(task_limit=2))) == 2
    assert [task.id for task in select_tasks(tasks, ExecutionConfig(task_ids=["c", "a"]))] == [
        "c",
        "a",
    ]


def test_runtime_calls_are_scored_without_execution():
    task = BenchmarkTask.model_validate_json(task_line("a"))
    result = InferenceResult(
        text="",
        tool_calls=[
            {
                "type": "function",
                "function": {"name": "add", "arguments": '{"left":2,"right":3}'},
            }
        ],
        raw_response={},
        finish_reason="tool_calls",
        input_tokens=5,
        output_tokens=7,
        time_to_first_token_ms=None,
        generation_duration_ms=12,
        total_duration_ms=12,
    )
    assert evaluate_task(task, result)["correct"]


def test_summary_uses_only_recorded_measurements():
    summary = summarize(
        [
            {"latency_ms": 100.0, "evaluation": {"correct": True}},
            {"latency_ms": 250.0, "evaluation": {"correct": False}},
        ]
    )
    assert summary["sample_count"] == 2
    assert summary["successes"] == 1
    assert summary["p95_latency_ms"] == 250.0
    assert summary["resource_metrics"]["energy_joules"] is None
    assert summary["classification"] == "measured"


def test_dry_run_checks_runtime_and_emits_no_score(tmp_path: Path):
    dataset = tmp_path / "tasks.jsonl"
    dataset.write_text(task_line("only"))
    model = tmp_path / "model.gguf"
    model.write_bytes(b"GGUF" + b"test fixture, not a usable model")

    class RuntimeStub:
        def __init__(self, **_: object):
            pass

        def validate_model(self):
            return {"valid": True}

    config = ExperimentConfig(
        name="dry-run",
        suite="custom-jsonl",
        dataset_path=dataset,
        model_path=model,
    )
    result = run_experiment(config, dry_run=True, runtime_factory=RuntimeStub)
    assert result["classification"] == "not_run"
    assert result["task_count"] == 1
    assert "summary" not in result


def test_yaml_paths_resolve_relative_to_config(tmp_path: Path):
    (tmp_path / "tasks.jsonl").write_text(task_line("task"))
    (tmp_path / "model.gguf").write_bytes(b"GGUF" + b"fixture")
    config = tmp_path / "run.yaml"
    config.write_text(
        "experiment:\n"
        "  name: relative-paths\n"
        "  suite: custom-jsonl\n"
        "  dataset_path: tasks.jsonl\n"
        "  model_path: model.gguf\n"
    )
    loaded = load_config(config)
    assert loaded.dataset_path == tmp_path / "tasks.jsonl"
    assert loaded.model_path == tmp_path / "model.gguf"


def test_runner_preserves_infrastructure_failures_in_attempts(tmp_path: Path):
    dataset = tmp_path / "tasks.jsonl"
    dataset.write_text(task_line("a") + "\n" + task_line("b"))
    model = tmp_path / "model.gguf"
    model.write_bytes(b"GGUF" + b"fixture")
    output_dir = tmp_path / "runs"

    class RuntimeStub:
        def __init__(self, **_: object):
            self.calls = 0

        def validate_model(self):
            return {"valid": True}

        def __enter__(self):
            return self

        def __exit__(self, *_: object):
            return None

        def health_check(self):
            return True

        def generate(self, *_: object, **__: object):
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("local request timed out")
            return InferenceResult(
                text="",
                tool_calls=[
                    {
                        "type": "function",
                        "function": {
                            "name": "add",
                            "arguments": '{"left":2,"right":3}',
                        },
                    }
                ],
                raw_response={},
                finish_reason="tool_calls",
                input_tokens=5,
                output_tokens=7,
                time_to_first_token_ms=None,
                generation_duration_ms=12,
                total_duration_ms=12,
            )

    config = ExperimentConfig(
        name="runtime-failure",
        suite="custom-jsonl",
        dataset_path=dataset,
        model_path=model,
        output_dir=output_dir,
    )
    result = run_experiment(config, runtime_factory=RuntimeStub)
    assert result["status"] == "completed_with_errors"
    assert result["summary"]["infrastructure_failures"] == 1
    attempts = [
        json.loads(line)
        for line in (Path(result["artifact_dir"]) / "attempts.jsonl").read_text().splitlines()
    ]
    assert attempts[0]["infrastructure_error"]["type"] == "TimeoutError"
    assert attempts[0]["evaluation"] is None
    assert attempts[1]["evaluation"]["correct"] is True
