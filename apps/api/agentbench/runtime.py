"""Minimal local llama.cpp server adapter with process and request boundaries."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx


@dataclass
class InferenceResult:
    text: str
    tool_calls: list[dict[str, Any]]
    raw_response: dict[str, Any]
    finish_reason: str | None
    input_tokens: int | None
    output_tokens: int | None
    time_to_first_token_ms: float | None
    generation_duration_ms: float
    total_duration_ms: float
    peak_ram_bytes: int | None = None
    peak_vram_bytes: int | None = None
    energy_joules: float | None = None
    runtime_errors: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LlamaCppRuntime:
    """Manage one llama-server process and its local OpenAI-compatible endpoint."""

    def __init__(
        self,
        model_path: str | Path,
        *,
        binary: str = "llama-server",
        host: str = "127.0.0.1",
        port: int | None = None,
        context_size: int = 8192,
        threads: int | None = None,
        gpu_layers: int = 0,
        timeout_seconds: float = 120,
        log_path: str | Path | None = None,
    ) -> None:
        self.model_path = Path(model_path).expanduser().resolve()
        self.binary = shutil.which(binary)
        self.host = host
        self.port = port or self._free_port()
        self.context_size = context_size
        self.threads = threads
        self.gpu_layers = gpu_layers
        self.timeout_seconds = timeout_seconds
        self.log_path = Path(log_path) if log_path else None
        self.process: subprocess.Popen[bytes] | None = None
        self._log_handle: Any = None
        self.base_url = f"http://{host}:{self.port}"

    @staticmethod
    def _free_port() -> int:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def validate_model(self) -> dict[str, Any]:
        if self.host not in {"127.0.0.1", "localhost", "::1"}:
            return {"valid": False, "reason": "llama-server may only bind to a loopback interface"}
        if not self.binary:
            return {"valid": False, "reason": "llama-server binary was not found on PATH"}
        if not self.model_path.is_file() or self.model_path.suffix.lower() != ".gguf":
            return {"valid": False, "reason": "model_path must be an existing local GGUF file"}
        try:
            with self.model_path.open("rb") as model_file:
                magic = model_file.read(4)
        except OSError as exc:
            return {"valid": False, "reason": f"Could not read model artifact: {exc}"}
        if magic != b"GGUF":
            return {"valid": False, "reason": "model_path does not contain a GGUF header"}
        if self.context_size <= 0 or self.threads is not None and self.threads <= 0:
            return {"valid": False, "reason": "context_size and threads must be positive"}
        if self.gpu_layers < 0:
            return {"valid": False, "reason": "gpu_layers must be nonnegative"}
        return {
            "valid": True,
            "path": str(self.model_path),
            "size_bytes": self.model_path.stat().st_size,
        }

    def start(self, *, wait_seconds: float = 60) -> None:
        validation = self.validate_model()
        if not validation["valid"]:
            raise ValueError(validation["reason"])
        if self.log_path:
            log_file = self.log_path
        else:
            fd, filename = tempfile.mkstemp(prefix="agentbench-llama-", suffix=".log")
            os.close(fd)
            log_file = Path(filename)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = log_file.open("ab")
        command = [
            str(self.binary),
            "--model",
            str(self.model_path),
            "--host",
            self.host,
            "--port",
            str(self.port),
            "--ctx-size",
            str(self.context_size),
            "--n-gpu-layers",
            str(self.gpu_layers),
            "--jinja",
        ]
        if self.threads is not None:
            command.extend(["--threads", str(self.threads)])
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            shell=False,
        )
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                return_code = self.process.returncode
                self.shutdown()
                raise RuntimeError(f"llama-server exited with status {return_code}; see {log_file}")
            try:
                response = httpx.get(f"{self.base_url}/health", timeout=1)
                if response.is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        self.shutdown()
        raise TimeoutError(f"llama-server did not become healthy within {wait_seconds} seconds")

    def health_check(self) -> bool:
        if self.process is None or self.process.poll() is not None:
            return False
        try:
            return httpx.get(f"{self.base_url}/health", timeout=2).is_success
        except httpx.HTTPError:
            return False

    def generate(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0,
        max_tokens: int = 1024,
        parallel_tool_calls: bool = False,
    ) -> InferenceResult:
        if not self.health_check():
            raise RuntimeError("llama-server is not healthy")
        payload: dict[str, Any] = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload.update(
                {"tools": tools, "tool_choice": "auto", "parallel_tool_calls": parallel_tool_calls}
            )
        started = time.perf_counter()
        response = httpx.post(
            f"{self.base_url}/v1/chat/completions", json=payload, timeout=self.timeout_seconds
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.raise_for_status()
        raw = response.json()
        choice = raw["choices"][0]
        message = choice["message"]
        return InferenceResult(
            text=message.get("content") or "",
            tool_calls=message.get("tool_calls") or [],
            raw_response=raw,
            finish_reason=choice.get("finish_reason"),
            input_tokens=raw.get("usage", {}).get("prompt_tokens"),
            output_tokens=raw.get("usage", {}).get("completion_tokens"),
            time_to_first_token_ms=None,
            generation_duration_ms=elapsed_ms,
            total_duration_ms=elapsed_ms,
            runtime_errors=[],
        )

    def shutdown(self, *, grace_seconds: float = 5) -> None:
        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=grace_seconds)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=grace_seconds)
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None

    def __enter__(self) -> LlamaCppRuntime:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.shutdown()
