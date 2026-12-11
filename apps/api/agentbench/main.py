from __future__ import annotations

import os
import platform
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from statistics import NormalDist
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agentbench.evaluator import wilson_interval

APP_VERSION = "0.1.0"
app = FastAPI(
    title="AgentBench Local API",
    version=APP_VERSION,
    description="Local-first benchmark control API. Demo data is synthetic and clearly labeled.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1):[0-9]+$",
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)


class Policy(BaseModel):
    name: str = "local-policy"
    minimum_task_success_rate: float = Field(default=0.95, ge=0, le=1)
    minimum_tool_call_accuracy: float = Field(default=0.98, ge=0, le=1)
    maximum_malformed_call_rate: float = Field(default=0.01, ge=0, le=1)
    maximum_false_invocation_rate: float = Field(default=0.005, ge=0, le=1)
    maximum_p95_latency_ms: float | None = Field(default=None, gt=0)
    maximum_peak_memory_gb: float | None = Field(default=None, gt=0)
    minimum_task_count: int = Field(default=200, ge=1)
    confidence_level: float = Field(default=0.95, gt=0, lt=1)


class ExperimentConfig(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    suite: str = "bfcl-v4"
    categories: list[str] = Field(default_factory=list)
    repetitions: int = Field(default=1, ge=1, le=100)
    seeds: list[int] = Field(default_factory=lambda: [42])
    models: list[str] = Field(default_factory=list)
    quantizations: list[str] = Field(default_factory=list)
    runtimes: list[str] = Field(default_factory=list)
    timeout_seconds: int = Field(default=120, ge=1, le=3600)
    concurrency: int = Field(default=1, ge=1, le=1)


class PolicyResult(BaseModel):
    verdict: str
    checks: list[dict[str, Any]]
    eligible: bool
    measured: bool = False


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": APP_VERSION,
        "data_mode": "local",
        "timestamp": datetime.now(UTC).isoformat(),
    }


def command_version(command: str, args: list[str]) -> dict[str, Any]:
    path = shutil.which(command)
    if not path:
        return {"available": False, "path": None, "version": None}
    try:
        result = subprocess.run(
            [path, *args], capture_output=True, text=True, timeout=3, check=False
        )
        text = (result.stdout or result.stderr).strip().splitlines()
        return {"available": True, "path": path, "version": text[0][:180] if text else None}
    except (OSError, subprocess.TimeoutExpired):
        return {"available": True, "path": path, "version": None}


@app.get("/api/hardware")
def hardware() -> dict[str, Any]:
    logical = os.cpu_count()
    physical = None
    memory = None
    try:
        import psutil

        memory = psutil.virtual_memory().total
        logical = psutil.cpu_count(logical=True)
        physical = psutil.cpu_count(logical=False)
    except ImportError:
        if platform.system() == "Darwin":
            for key, target in (("hw.memsize", "memory"), ("hw.physicalcpu", "physical")):
                try:
                    value = subprocess.run(
                        ["sysctl", "-n", key], capture_output=True, text=True, timeout=2, check=True
                    ).stdout.strip()
                    if target == "memory":
                        memory = int(value)
                    else:
                        physical = int(value)
                except (OSError, ValueError, subprocess.SubprocessError):
                    pass
        elif platform.system() == "Linux":
            try:
                for line in Path("/proc/meminfo").read_text().splitlines():
                    if line.startswith("MemTotal:"):
                        memory = int(line.split()[1]) * 1024
                        break
            except (OSError, ValueError):
                pass
    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "architecture": platform.machine(),
        "cpu_model": platform.processor() or None,
        "logical_cores": logical,
        "physical_cores": physical,
        "ram_bytes": memory,
        "disk_free_bytes": shutil.disk_usage(Path.home()).free,
        "gpu": None,
        "privacy": "No serial numbers or unique device identifiers are collected.",
    }


@app.get("/api/runtimes")
def runtimes() -> list[dict[str, Any]]:
    return [
        {
            "id": "llama.cpp",
            "binary": command_version("llama-server", ["--version"]),
            "supported_formats": ["GGUF"],
            "status": "available" if shutil.which("llama-server") else "unavailable",
        },
        {
            "id": "MLX-LM",
            "binary": command_version("mlx_lm.server", ["--help"]),
            "platform_supported": platform.system() == "Darwin" and platform.machine() == "arm64",
            "status": "requires_optional_python_package",
        },
        {
            "id": "ONNX Runtime GenAI",
            "binary": {"available": False, "path": None, "version": None},
            "status": "requires_compatible_model_and_optional_package",
        },
    ]


@app.get("/api/models")
def models() -> list[dict[str, Any]]:
    return [
        {
            "id": "qwen3.5-4b",
            "name": "Qwen3.5-4B",
            "target_quantizations": ["Q4_K_M", "Q8_0"],
            "artifact_status": "unresolved",
        },
        {
            "id": "qwen3.5-9b",
            "name": "Qwen3.5-9B",
            "target_quantizations": ["Q4_K_M", "Q8_0"],
            "artifact_status": "unresolved",
        },
        {
            "id": "gemma-4-e4b",
            "name": "Gemma 4 E4B",
            "target_quantizations": ["Q4_K_M", "Q8_0"],
            "artifact_status": "unresolved",
        },
    ]


@app.get("/api/benchmarks")
def benchmarks() -> list[dict[str, Any]]:
    return [
        {
            "id": "bfcl-v4",
            "name": "Berkeley Function-Calling Leaderboard v4",
            "status": "not_synced",
            "source": "https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard",
        },
        {
            "id": "synthetic-smoke",
            "name": "Synthetic smoke fixtures",
            "status": "available",
            "classification": "synthetic",
        },
    ]


@app.post("/api/experiments/validate")
def validate_experiment(config: ExperimentConfig) -> dict[str, Any]:
    if not config.models or not config.runtimes:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "MATRIX_EMPTY",
                "message": "At least one model and runtime are required.",
            },
        )
    available = {item["id"]: item for item in runtimes()}
    compat = [
        {
            "model": model,
            "runtime": runtime,
            "status": "ready"
            if available.get(runtime, {}).get("status") == "available"
            else "unsupported_or_unavailable",
        }
        for model in config.models
        for runtime in config.runtimes
    ]
    return {
        "valid": True,
        "experiment_id": str(uuid.uuid4()),
        "suite": config.suite,
        "configurations": compat,
        "task_execution_count": config.repetitions * max(1, len(config.categories)),
        "note": "Validation does not download models or datasets and does not start an experiment.",
    }


@app.post("/api/policies/evaluate", response_model=PolicyResult)
def evaluate_policy(policy: Policy, evidence: dict[str, Any]) -> PolicyResult:
    required = {"task_success_rate", "tool_call_accuracy", "malformed_call_rate", "task_count"}
    missing = sorted(required - evidence.keys())
    if missing:
        return PolicyResult(
            verdict="INSUFFICIENT EVIDENCE",
            eligible=False,
            checks=[{"check": "coverage", "passed": False, "missing": missing}],
        )
    is_measured = evidence.get("classification") == "measured"
    checks = [
        {
            "check": "task_success_rate",
            "value": evidence["task_success_rate"],
            "threshold": policy.minimum_task_success_rate,
            "passed": evidence["task_success_rate"] >= policy.minimum_task_success_rate,
        },
        {
            "check": "tool_call_accuracy",
            "value": evidence["tool_call_accuracy"],
            "threshold": policy.minimum_tool_call_accuracy,
            "passed": evidence["tool_call_accuracy"] >= policy.minimum_tool_call_accuracy,
        },
        {
            "check": "malformed_call_rate",
            "value": evidence["malformed_call_rate"],
            "threshold": policy.maximum_malformed_call_rate,
            "passed": evidence["malformed_call_rate"] <= policy.maximum_malformed_call_rate,
        },
        {
            "check": "task_count",
            "value": evidence["task_count"],
            "threshold": policy.minimum_task_count,
            "passed": evidence["task_count"] >= policy.minimum_task_count,
        },
    ]
    confidence_z = NormalDist().inv_cdf(0.5 + policy.confidence_level / 2)
    confidence_requirements = {
        "task_success_rate": ("task_successes", "task_count", "lower", "minimum_task_success_rate"),
        "tool_call_accuracy": (
            "correct_tool_calls",
            "tool_call_count",
            "lower",
            "minimum_tool_call_accuracy",
        ),
        "malformed_call_rate": (
            "malformed_calls",
            "call_count",
            "upper",
            "maximum_malformed_call_rate",
        ),
        "false_invocation_rate": (
            "false_invocations",
            "task_count",
            "upper",
            "maximum_false_invocation_rate",
        ),
    }
    if is_measured:
        if not any(check["check"] == "false_invocation_rate" for check in checks):
            checks.append(
                {
                    "check": "false_invocation_rate",
                    "value": evidence.get("false_invocation_rate"),
                    "threshold": policy.maximum_false_invocation_rate,
                    "passed": evidence.get("false_invocation_rate") is not None
                    and evidence["false_invocation_rate"] <= policy.maximum_false_invocation_rate,
                }
            )
        for metric, (
            success_key,
            count_key,
            bound_side,
            threshold_key,
        ) in confidence_requirements.items():
            successes = evidence.get(success_key)
            count = evidence.get(count_key)
            if (
                not isinstance(successes, int)
                or not isinstance(count, int)
                or count <= 0
                or not 0 <= successes <= count
            ):
                checks.append(
                    {
                        "check": f"{metric}_confidence_bound",
                        "passed": False,
                        "reason": (
                            f"Measured evidence requires valid {success_key} and "
                            f"{count_key} counts."
                        ),
                    }
                )
                continue
            interval = wilson_interval(successes, count, confidence_z)
            bound = interval[0] if bound_side == "lower" else interval[1]
            threshold = getattr(policy, threshold_key)
            checks.append(
                {
                    "check": f"{metric}_confidence_bound",
                    "value": bound,
                    "interval": list(interval),
                    "threshold": threshold,
                    "passed": bound >= threshold if bound_side == "lower" else bound <= threshold,
                }
            )
    if policy.maximum_p95_latency_ms is not None:
        value = evidence.get("p95_latency_ms")
        checks.append(
            {
                "check": "p95_latency_ms",
                "value": value,
                "threshold": policy.maximum_p95_latency_ms,
                "passed": value is not None and value <= policy.maximum_p95_latency_ms,
            }
        )
    if policy.maximum_peak_memory_gb is not None:
        value = evidence.get("peak_memory_gb")
        checks.append(
            {
                "check": "peak_memory_gb",
                "value": value,
                "threshold": policy.maximum_peak_memory_gb,
                "passed": value is not None and value <= policy.maximum_peak_memory_gb,
            }
        )
    passed = all(check["passed"] for check in checks)
    return PolicyResult(
        verdict="CONDITIONAL"
        if evidence.get("classification") == "synthetic" and passed
        else "MEETS POLICY"
        if passed
        else "BELOW THRESHOLD",
        eligible=passed,
        measured=is_measured,
        checks=checks,
    )


@app.get("/api/policies")
def policies() -> list[dict[str, Any]]:
    return []


@app.post("/api/experiments")
def create_experiment(config: ExperimentConfig) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "name": config.name,
        "status": "validated",
        "created_at": datetime.now(UTC).isoformat(),
        "classification": "not_run",
    }


@app.get("/api/leaderboard")
def leaderboard() -> dict[str, Any]:
    return {
        "items": [],
        "total": 0,
        "data_classification": "measured",
        "message": "No measured benchmark runs are present.",
    }
