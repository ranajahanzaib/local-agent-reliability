"""Sequential local benchmark runner for explicitly supplied custom JSONL tasks."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import statistics
import subprocess
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from agentbench.evaluator import evaluate_calls, validate_arguments, wilson_interval
from agentbench.runtime import InferenceResult, LlamaCppRuntime

MAX_DATASET_BYTES = 100 * 1024 * 1024
MAX_TASK_LINE_BYTES = 1024 * 1024


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(pattern=r"^(system|user|assistant|tool)$")
    content: str | None = None
    tool_call_id: str | None = None
    name: str | None = None


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class BenchmarkTask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=200)
    category: str = Field(default="custom")
    messages: list[ChatMessage] = Field(min_length=1)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    expected_tool_calls: list[ToolCall] = Field(default_factory=list)


class SamplingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperature: float = Field(default=0, ge=0)
    max_output_tokens: int = Field(default=1024, ge=1, le=32768)
    parallel_tool_calls: bool = False


class RuntimeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    context_size: int = Field(default=8192, ge=1)
    threads: int | None = Field(default=None, ge=1)
    gpu_layers: int = Field(default=0, ge=0)
    port: int | None = Field(default=None, ge=1, le=65535)


class ExecutionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timeout_seconds: int = Field(default=120, ge=1, le=3600)
    seed: int = 42
    task_limit: int | None = Field(default=None, ge=1)
    task_ids: list[str] = Field(default_factory=list)


class ExperimentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    suite: str
    dataset_path: Path
    model_path: Path
    output_dir: Path = Path("artifacts")
    sampling: SamplingConfig = Field(default_factory=SamplingConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)

    @field_validator("suite")
    @classmethod
    def supported_suite(cls, value: str) -> str:
        if value != "custom-jsonl":
            raise ValueError(
                "Only custom-jsonl runs are supported here. BFCL must use its official evaluator."
            )
        return value


def load_config(path: Path) -> ExperimentConfig:
    """Read and validate a YAML or JSON experiment configuration."""
    if path.suffix.lower() == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
    elif path.suffix.lower() in {".yaml", ".yml"}:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    else:
        raise ValueError("Configuration file must use .yaml, .yml, or .json")
    if not isinstance(raw, dict) or not isinstance(raw.get("experiment"), dict):
        raise ValueError("Config must contain an experiment object")
    exp = raw["experiment"]
    dataset_path = exp.get("dataset_path")
    model_path = exp.get("model_path")
    execution = raw.get("execution", {})
    sampling = exp.get("sampling", {})
    runtime = exp.get("runtime", {})
    if not dataset_path or not model_path:
        raise ValueError("experiment.dataset_path and experiment.model_path are required")
    base_dir = path.expanduser().resolve().parent
    dataset = Path(dataset_path).expanduser()
    model = Path(model_path).expanduser()
    output = Path(raw.get("output_dir", "artifacts")).expanduser()
    if not dataset.is_absolute():
        dataset = base_dir / dataset
    if not model.is_absolute():
        model = base_dir / model
    if not output.is_absolute():
        output = base_dir / output
    return ExperimentConfig.model_validate(
        {
            "name": exp.get("name"),
            "suite": exp.get("suite"),
            "dataset_path": dataset,
            "model_path": model,
            "output_dir": output,
            "sampling": sampling,
            "runtime": runtime,
            "execution": execution,
        }
    )


def load_jsonl(path: Path) -> tuple[list[BenchmarkTask], str]:
    """Validate custom task JSONL and return tasks plus the exact file SHA-256."""
    source = path.expanduser().resolve(strict=True)
    if not source.is_file() or source.stat().st_size > MAX_DATASET_BYTES:
        raise ValueError("Task dataset must be a file no larger than 100 MiB")
    digest = hashlib.sha256()
    tasks: list[BenchmarkTask] = []
    seen: set[str] = set()
    with source.open("rb") as handle:
        for line_number, line in enumerate(handle, start=1):
            digest.update(line)
            if len(line) > MAX_TASK_LINE_BYTES:
                raise ValueError(f"Task line {line_number} exceeds the 1 MiB limit")
            if not line.strip():
                continue
            try:
                task = BenchmarkTask.model_validate_json(line)
            except ValidationError as exc:
                raise ValueError(f"Invalid task at line {line_number}: {exc}") from exc
            if task.id in seen:
                raise ValueError(f"Duplicate task id at line {line_number}: {task.id}")
            seen.add(task.id)
            validate_task_tools(task, line_number)
            tasks.append(task)
    if not tasks:
        raise ValueError("Task dataset contains no tasks")
    return tasks, digest.hexdigest()


def validate_task_tools(task: BenchmarkTask, line_number: int = 0) -> None:
    names: set[str] = set()
    for tool in task.tools:
        function = tool.get("function", {})
        name = function.get("name")
        if tool.get("type") != "function" or not isinstance(name, str) or not name:
            raise ValueError(f"Task {task.id} has an invalid function tool definition")
        if name in names:
            raise ValueError(f"Task {task.id} has duplicate tool name: {name}")
        names.add(name)
        schema = function.get("parameters", {"type": "object"})
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise ValueError(f"Task {task.id} tool {name} needs an object parameters schema")
    for expected in task.expected_tool_calls:
        if expected.name not in names:
            raise ValueError(
                f"Task {task.id} expected tool {expected.name!r}, but it is not defined"
            )
        schema = next(
            tool["function"].get("parameters", {"type": "object"})
            for tool in task.tools
            if tool["function"]["name"] == expected.name
        )
        errors = validate_arguments(expected.arguments, schema)
        if errors:
            raise ValueError(
                f"Task {task.id} has invalid expected arguments for {expected.name}: {errors}"
            )


def select_tasks(tasks: list[BenchmarkTask], config: ExecutionConfig) -> list[BenchmarkTask]:
    if config.task_ids:
        by_id = {task.id: task for task in tasks}
        missing = sorted(set(config.task_ids) - by_id.keys())
        if missing:
            raise ValueError(f"Unknown task IDs: {', '.join(missing)}")
        selected = [by_id[task_id] for task_id in config.task_ids]
    else:
        selected = list(tasks)
    if config.task_limit is not None:
        count = min(config.task_limit, len(selected))
        indexes = sorted(random.Random(config.seed).sample(range(len(selected)), count))
        selected = [selected[index] for index in indexes]
    return selected


def normalize_tool_calls(
    raw_calls: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str | None]:
    normalized: list[dict[str, Any]] = []
    for call in raw_calls:
        function = call.get("function", {})
        name = function.get("name")
        arguments = function.get("arguments", {})
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError as exc:
                return normalized, f"MALFORMED_JSON: {exc.msg}"
        if not isinstance(name, str) or not isinstance(arguments, dict):
            return normalized, "INVALID_TOOL_CALL"
        normalized.append({"name": name, "arguments": arguments})
    return normalized, None


def evaluate_task(task: BenchmarkTask, result: InferenceResult) -> dict[str, Any]:
    actual, parse_failure = normalize_tool_calls(result.tool_calls)
    schema_failures: list[dict[str, Any]] = []
    by_name = {tool["function"]["name"]: tool["function"] for tool in task.tools}
    for call in actual:
        function = by_name.get(call["name"])
        if function is None:
            schema_failures.append(
                {"failure": "HALLUCINATED_FUNCTION", "tool": call["name"], "errors": []}
            )
            continue
        errors = validate_arguments(
            call["arguments"], function.get("parameters", {"type": "object"})
        )
        if errors:
            schema_failures.append(
                {"failure": "INVALID_ARGUMENT_TYPE", "tool": call["name"], "errors": errors}
            )
    comparison = evaluate_calls([call.model_dump() for call in task.expected_tool_calls], actual)
    failure = parse_failure or (
        schema_failures[0]["failure"] if schema_failures else comparison["failure"]
    )
    correct = comparison["correct"] and parse_failure is None and not schema_failures
    return {
        "correct": correct,
        "failure": failure,
        "parse_failure": parse_failure,
        "schema_failures": schema_failures,
        "comparison": comparison,
    }


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def summarize(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [item for item in attempts if item.get("evaluation") is not None]
    latencies = [float(item["latency_ms"]) for item in completed]
    successes = sum(bool(item["evaluation"]["correct"]) for item in completed)
    interval = wilson_interval(successes, len(completed))
    return {
        "sample_count": len(completed),
        "successes": successes,
        "task_success_rate": successes / len(completed) if completed else None,
        "wilson_95_ci": list(interval) if interval else None,
        "p50_latency_ms": percentile(latencies, 0.50),
        "p95_latency_ms": percentile(latencies, 0.95),
        "mean_latency_ms": statistics.fmean(latencies) if latencies else None,
        "infrastructure_failures": len(attempts) - len(completed),
        "resource_metrics": {
            "peak_ram_bytes": None,
            "peak_vram_bytes": None,
            "energy_joules": None,
        },
        "classification": "measured" if completed else "no_measurements",
        "measurement_note": "Local llama-server inference; no model-generated tool is executed.",
    }


def safe_name(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip("-.")
    return slug[:80] or "experiment"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_checksums(directory: Path) -> None:
    entries = []
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.name != "checksums.sha256":
            entries.append(f"{file_sha256(path)}  {path.relative_to(directory).as_posix()}")
    (directory / "checksums.sha256").write_text("\n".join(entries) + "\n", encoding="utf-8")


def run_experiment(
    config: ExperimentConfig,
    *,
    dry_run: bool = False,
    runtime_factory: Callable[..., LlamaCppRuntime] = LlamaCppRuntime,
) -> dict[str, Any]:
    tasks, dataset_checksum = load_jsonl(config.dataset_path)
    selected = select_tasks(tasks, config.execution)
    if not config.model_path.expanduser().is_file():
        raise ValueError(f"Local model artifact does not exist: {config.model_path}")
    if config.model_path.suffix.lower() != ".gguf":
        raise ValueError("llama.cpp runs require a local GGUF artifact")
    runtime_args = {
        "model_path": config.model_path,
        "context_size": config.runtime.context_size,
        "threads": config.runtime.threads,
        "gpu_layers": config.runtime.gpu_layers,
        "timeout_seconds": config.execution.timeout_seconds,
        "port": config.runtime.port,
    }
    runtime = runtime_factory(**runtime_args)
    validation = runtime.validate_model()
    if not validation.get("valid"):
        raise ValueError(validation.get("reason", "Runtime validation failed"))
    preview = {
        "valid": True,
        "mode": "dry-run" if dry_run else "inference",
        "classification": "not_run" if dry_run else "measured",
        "suite": config.suite,
        "task_count": len(selected),
        "task_ids": [task.id for task in selected],
        "dataset_sha256": dataset_checksum,
        "model_filename": config.model_path.name,
        "model_sha256": file_sha256(config.model_path),
        "runtime": "llama.cpp",
        "note": "This custom JSONL evaluation is separate from official BFCL scoring.",
    }
    if dry_run:
        return preview

    run_id = str(uuid.uuid4())
    started_at = datetime.now(UTC)
    output_dir = config.output_dir.expanduser().resolve() / (
        safe_name(config.name) + "-" + run_id[:8]
    )
    output_dir.mkdir(parents=True, exist_ok=False)
    attempts: list[dict[str, Any]] = []
    status = "running"
    try:
        git_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=3, check=True
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        git_commit = None
    manifest = {
        "schema_version": 1,
        "run_id": run_id,
        "status": status,
        "classification": "not_run",
        "suite": config.suite,
        "task_ids": [task.id for task in selected],
        "dataset": {
            "filename": config.dataset_path.name,
            "sha256": dataset_checksum,
        },
        "model": {
            "filename": config.model_path.name,
            "sha256": preview["model_sha256"],
            "license": None,
            "revision": None,
        },
        "runtime": "llama.cpp",
        "configuration": config.model_dump(mode="json"),
        "created_at": started_at.isoformat(),
        "finished_at": None,
        "source_git_commit": git_commit,
        "notes": [
            "Custom JSONL exact tool-call evaluation; not official BFCL scoring.",
            "Model-generated tool calls are evaluated and never executed.",
            "Unsupported memory, energy, and time-to-first-token metrics are null.",
        ],
    }
    try:
        with runtime:
            for index, task in enumerate(selected, start=1):
                started = time.perf_counter()
                try:
                    result = runtime.generate(
                        [message.model_dump(exclude_none=True) for message in task.messages],
                        tools=task.tools or None,
                        temperature=config.sampling.temperature,
                        max_tokens=config.sampling.max_output_tokens,
                        parallel_tool_calls=config.sampling.parallel_tool_calls,
                    )
                except Exception as exc:
                    attempt = {
                        "task_id": task.id,
                        "category": task.category,
                        "attempt": 1,
                        "attempted_at": datetime.now(UTC).isoformat(),
                        "latency_ms": (time.perf_counter() - started) * 1000,
                        "evaluation": None,
                        "infrastructure_error": {
                            "type": type(exc).__name__,
                            "message": str(exc),
                        },
                    }
                    attempts.append(attempt)
                    with (output_dir / "attempts.jsonl").open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(attempt, sort_keys=True) + "\n")
                    print(
                        f"Infrastructure failure on {task.id}: {type(exc).__name__}",
                        flush=True,
                    )
                    if not runtime.health_check():
                        break
                    continue
                latency_ms = (time.perf_counter() - started) * 1000
                attempt = {
                    "task_id": task.id,
                    "category": task.category,
                    "attempt": 1,
                    "attempted_at": datetime.now(UTC).isoformat(),
                    "raw_model_text": result.text,
                    "runtime_tool_calls": result.tool_calls,
                    "raw_response": result.raw_response,
                    "runtime_finish_reason": result.finish_reason,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "latency_ms": latency_ms,
                    "evaluation": evaluate_task(task, result),
                }
                attempts.append(attempt)
                with (output_dir / "attempts.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(attempt, sort_keys=True, ensure_ascii=False) + "\n")
                print(f"Completed {index}/{len(selected)} tasks", flush=True)
        infrastructure_failures = sum(item.get("evaluation") is None for item in attempts)
        if infrastructure_failures:
            status = "completed_with_errors" if len(attempts) == len(selected) else "failed"
        else:
            status = "completed"
    except Exception as exc:
        status = "failed"
        manifest["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        finished_at = datetime.now(UTC)
        manifest["status"] = status
        manifest["finished_at"] = finished_at.isoformat()
        manifest["summary"] = summarize(attempts)
        manifest["classification"] = manifest["summary"]["classification"]
        (output_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        (output_dir / "summary.json").write_text(
            json.dumps(manifest["summary"], indent=2, sort_keys=True), encoding="utf-8"
        )
        write_checksums(output_dir)
    return {
        "run_id": run_id,
        "status": status,
        "artifact_dir": str(output_dir),
        "summary": manifest["summary"],
    }
