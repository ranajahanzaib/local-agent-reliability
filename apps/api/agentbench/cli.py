from __future__ import annotations

import json
import platform
import shutil
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="Local agent reliability benchmarking", no_args_is_help=True)
console = Console()


@app.command()
def doctor(
    json_output: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
) -> None:
    result = {
        "python": platform.python_version(),
        "llama_server": shutil.which("llama-server"),
        "host": platform.platform(),
        "status": "ready" if shutil.which("llama-server") else "no_runtime_detected",
    }
    if json_output:
        typer.echo(json.dumps(result, indent=2))
        return
    table = Table(title="AgentBench doctor")
    table.add_column("Check")
    table.add_column("Result")
    table.add_row("Python", result["python"])
    table.add_row("llama-server", result["llama_server"] or "not found")
    table.add_row("Platform", result["host"])
    console.print(table)
    if not result["llama_server"]:
        console.print(
            "No local llama.cpp runtime detected. Demo fixtures remain available.", style="yellow"
        )


@app.command()
def serve(host: str = typer.Option("127.0.0.1"), port: int = typer.Option(8000)) -> None:
    import uvicorn

    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise typer.BadParameter(
            "Remote binding requires a separately configured authenticated deployment."
        )
    uvicorn.run("agentbench.main:app", host=host, port=port, reload=False)


@app.command()
def verify_artifacts(directory: Path = typer.Argument(..., exists=True, file_okay=False)) -> None:
    manifest = directory / "checksums.sha256"
    if not manifest.is_file():
        raise typer.BadParameter("checksums.sha256 not found")
    import hashlib

    failures: list[str] = []
    for line in manifest.read_text().splitlines():
        digest, filename = line.split("  ", 1)
        path = (directory / filename).resolve()
        if directory.resolve() not in path.parents or not path.is_file():
            failures.append(filename)
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            failures.append(filename)
    if failures:
        console.print(f"Integrity verification failed: {', '.join(failures)}", style="red")
        raise typer.Exit(1)
    console.print("Artifact checksums verified.", style="green")


@app.command("validate")
def validate_experiment(
    config_path: Path = typer.Argument(..., exists=True, dir_okay=False),
) -> None:
    """Validate a custom JSONL experiment without starting inference."""
    from agentbench.benchmark import load_config, load_jsonl, select_tasks

    try:
        config = load_config(config_path)
        tasks, checksum = load_jsonl(config.dataset_path)
        selected = select_tasks(tasks, config.execution)
        if not config.model_path.is_file():
            raise ValueError(f"Local model artifact does not exist: {config.model_path}")
        if config.model_path.suffix.lower() != ".gguf":
            raise ValueError("llama.cpp requires a local GGUF artifact")
        from agentbench.runtime import LlamaCppRuntime

        runtime = LlamaCppRuntime(
            config.model_path,
            context_size=config.runtime.context_size,
            threads=config.runtime.threads,
            gpu_layers=config.runtime.gpu_layers,
            timeout_seconds=config.execution.timeout_seconds,
            port=config.runtime.port,
        )
        validation = runtime.validate_model()
        if not validation["valid"]:
            raise ValueError(validation["reason"])
    except Exception as exc:
        console.print(f"Invalid experiment: {exc}", style="red")
        raise typer.Exit(2) from exc
    table = Table(title="Validated custom JSONL experiment")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Name", config.name)
    table.add_row("Suite", config.suite)
    table.add_row("Tasks", str(len(selected)))
    table.add_row("Dataset SHA-256", checksum)
    table.add_row("Model", config.model_path.name)
    table.add_row("Runtime", "llama.cpp")
    console.print(table)
    console.print("No model was started and no tasks were evaluated.", style="yellow")


@app.command("run")
def run_experiment_command(
    config_path: Path = typer.Argument(..., exists=True, dir_okay=False),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate inputs without inference"),
) -> None:
    """Run tasks from a custom JSONL suite using a local llama.cpp model."""
    from agentbench.benchmark import load_config, run_experiment

    try:
        config = load_config(config_path)
        result = run_experiment(config, dry_run=dry_run)
    except Exception as exc:
        console.print(f"Experiment failed: {exc}", style="red")
        raise typer.Exit(2) from exc
    if dry_run:
        console.print_json(json.dumps(result, indent=2))
        console.print(
            "Dry run only: no model was started and no scores were produced.", style="yellow"
        )
        return
    table = Table(title=f"Run {result['run_id']}")
    table.add_column("Metric")
    table.add_column("Value")
    for key, value in result["summary"].items():
        table.add_row(key, json.dumps(value) if isinstance(value, (dict, list)) else str(value))
    console.print(table)
    console.print(f"Artifacts: {result['artifact_dir']}")
    if result["status"] != "completed":
        raise typer.Exit(1)
