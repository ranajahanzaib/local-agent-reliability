# Custom JSONL benchmark tasks

The local runner accepts a deliberately narrow format for controlled tool-call experiments. It does not execute returned tools. Each JSONL record contains:

- id: unique stable task ID
- category: caller-defined category label
- messages: chat messages supplied to llama-server
- tools: OpenAI-compatible function tool definitions with JSON Schema parameters
- expected_tool_calls: exact ordered list of expected function names and argument objects

A sample dataset is in fixtures/custom_jsonl_example.jsonl. It is synthetic input data, not a benchmark result.

Create a YAML file with the following shape, using paths to a real local GGUF model and your task JSONL file:

    experiment:
      name: my-local-run
      suite: custom-jsonl
      dataset_path: /absolute/path/tasks.jsonl
      model_path: /absolute/path/model.gguf
      sampling:
        temperature: 0
        max_output_tokens: 512
      runtime:
        context_size: 8192
        threads: 8
        gpu_layers: 0
      execution:
        timeout_seconds: 120
        task_limit: 20
        seed: 42
    output_dir: /absolute/path/artifacts

Validate before inference:

    uv run agentbench validate experiment.yaml

Review model and dataset paths, then launch explicitly:

    uv run agentbench run experiment.yaml --dry-run
    uv run agentbench run experiment.yaml

Task selection with task_limit uses deterministic sampling from the configured seed and retains source order in the run. task_ids selects an explicit list in the given order. The runner records the exact selected IDs and dataset SHA-256.

Runs from this adapter are labeled custom-jsonl; they are not official BFCL scores. BFCL tasks require BFCL's official category semantics and evaluator, which are not integrated yet. Local artifacts may contain task prompts and raw model responses. Review and sanitize them before sharing.
