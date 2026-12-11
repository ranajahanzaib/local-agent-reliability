# AgentBench

AgentBench is a local-first toolkit for evaluating tool-calling reliability in language models. It combines a Next.js dashboard, a local FastAPI control service, and a command-line runner for custom JSONL tasks using `llama.cpp`.

> **Project status:** The dashboard currently displays clearly labeled synthetic demo data. The custom JSONL runner can evaluate a local GGUF model through `llama-server` and write checksummed artifacts. This repository contains no real benchmark results. Official BFCL evaluation, durable run storage, additional runtime adapters, and complete reporting are not available yet.

![AgentBench Overview Dashboard](docs/screenshots/overview.png)

## Features

- **Engineering console (`apps/dashboard`)**: Explore synthetic demo results, configure reliability policies, inspect task-depth curves, and view live local hardware and runtime discovery from the API.
- **FastAPI service & CLI (`apps/api/agentbench`)**: Local hardware/runtime discovery, experiment matrix validation, Wilson-interval policy evaluation, and SHA-256 artifact verification.
- **Custom JSONL runner (`llama.cpp`)**: Sequential inference through a local `llama-server` process with deterministic task subsetting.
- **Exact tool-call & schema scoring**: Model-generated tool calls are recorded and scored against declared JSON Schema parameters; they are never executed.
- **Reproducible artifacts**: Run manifests, raw responses, summaries, and `checksums.sha256` verification manifests.

Synthetic dashboard values are examples only. They must not be used as measured model performance.

## Dashboard & Views

| Reliability Matrix                                                                                      | Minimum Safe Brain                                                                  |
| ------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| ![Reliability Matrix](docs/screenshots/reliability-matrix.png)                                          | ![Minimum Safe Brain](docs/screenshots/minimum-safe-brain.png)                      |
| Task-class reliability heatmap across `Simple`, `Parallel`, `Multi-turn`, and `Irrelevance` categories. | Interactive policy threshold editor evaluating the smallest eligible configuration. |

**Local Hardware & Runtime Discovery**

![Hardware and Runtime Discovery](docs/screenshots/hardware.png)

When connected to the local FastAPI backend, the **Hardware** view reports host platform, CPU cores, system RAM, available disk space, and locally detected inference runtimes (`llama.cpp`, `MLX-LM`, `ONNX Runtime GenAI`).

## Requirements

- Node.js 22 or later and pnpm 12 for the dashboard.
- Python 3.11 or later and [uv](https://docs.astral.sh/uv/) for the API and CLI.
- A local `llama-server` binary and a compatible GGUF model file for inference runs.

The dashboard preview and API do not require model weights, API keys, or other credentials.

## Quick start

Install dependencies:

```bash
make setup
```

Start the dashboard:

```bash
make dev
```

Open [http://localhost:3000](http://localhost:3000). Its charts and sample runs use synthetic fixtures.

In a separate terminal, start the local API:

```bash
make api
```

The API listens on `127.0.0.1:8000` by default (override the dashboard's target with `NEXT_PUBLIC_AGENTBENCH_API_URL` if needed). Its OpenAPI documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The API and CLI bind to loopback interfaces only and are intended for single-user local development; they do not provide authentication.

## CLI & API

Check local environment and runtime availability:

```bash
uv run agentbench doctor
```

Example output on a host without `llama-server` installed:

```text
               AgentBench doctor
┏━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Check        ┃ Result                       ┃
┡━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ Python       │ 3.12.11                      │
│ llama-server │ not found                    │
│ Platform     │ macOS-27.2.1-arm64-arm-64bit │
└──────────────┴──────────────────────────────┘
No local llama.cpp runtime detected. Demo fixtures remain available.
```

Available CLI commands:

- `agentbench doctor [--json]` — Inspect Python, platform, and `llama-server` availability.
- `agentbench serve [--host 127.0.0.1] [--port 8000]` — Start the local FastAPI control server.
- `agentbench validate <config.yaml>` — Validate a custom JSONL experiment and local `.gguf` artifact without starting inference.
- `agentbench run <config.yaml> [--dry-run]` — Execute a custom JSONL suite against `llama-server` and write checksummed artifacts.
- `agentbench verify-artifacts <directory>` — Verify `checksums.sha256` integrity for a completed run directory.

Core API endpoints:

- `GET /api/health` — Service status and version.
- `GET /api/hardware` — Host CPU, memory, and free disk discovery.
- `GET /api/runtimes` — Local runtime availability (`llama.cpp`, `MLX-LM`, `ONNX Runtime GenAI`).
- `POST /api/experiments/validate` — Validate experiment matrix configuration.
- `POST /api/policies/evaluate` — Evaluate reliability evidence against policy thresholds and Wilson confidence bounds.

## Run a custom JSONL benchmark

See [the custom JSONL guide](docs/custom-jsonl.md) for the task format and a complete configuration example. Validate the configuration, review its input paths, then run:

```bash
uv run agentbench validate experiment.yaml
uv run agentbench run experiment.yaml --dry-run
uv run agentbench run experiment.yaml
```

The runner requires a local `.gguf` model file and a `llama-server` binary on `PATH`. Dry runs validate inputs without starting inference or producing scores. A completed inference run writes a manifest, task attempts, summary, and checksum manifest under the configured output directory. Artifacts can include task prompts and model responses; review them before sharing.

Custom JSONL results use AgentBench's exact ordered-call metric. They are not official BFCL scores. The [example task fixture](fixtures/custom_jsonl_example.jsonl) is synthetic input data, not a result.

## Benchmark provenance and limitations

The intended primary benchmark is [Berkeley Function-Calling Leaderboard (BFCL) v4](https://github.com/ShishirPatil/gorilla/tree/main/berkeley-function-call-leaderboard). This release does not sync BFCL data or run its official evaluator. It does not combine custom JSONL and BFCL scores.

The dashboard's model and benchmark catalogs are informational. They do not verify that a model artifact exists, that its license permits a particular use, or that a runtime supports a given configuration. AgentBench does not download model weights or datasets automatically.

Unsupported hardware and energy metrics are reported as unavailable, not zero. Policy verdicts are engineering evidence and do not guarantee that a model is safe for production use.

## Development

```bash
make test
make lint
make typecheck
make build
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines and [SECURITY.md](.github/SECURITY.md) to report a vulnerability.

## License & Custom Work

[![Hire me](https://img.shields.io/badge/Open%20to%20work-work%40withrana.com-brightgreen)](mailto:work@withrana.com) [![LinkedIn](https://img.shields.io/badge/LinkedIn-workwithrana-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/workwithrana)
[![Upwork](https://img.shields.io/badge/Upwork-Hire%20Me-14A800?style=flat&logo=upwork&logoColor=white)](https://www.upwork.com/freelancers/~01bbcf6edb91a8df5f)
[![Contra](https://img.shields.io/badge/Contra-Hire%20Me-000000?style=flat)](https://contra.com/ranajahanzaib/)

**License:** MIT, see [LICENSE](LICENSE). Free for personal, academic, and commercial use.

**Author:** Rana Jahanzaib

**Need this built for your stack?** Email me what you're working on: work@withrana.com
