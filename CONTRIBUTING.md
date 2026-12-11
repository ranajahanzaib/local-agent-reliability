# Contributing

Contributions that improve AgentBench's correctness, usability, documentation, or test coverage are welcome. For larger changes, open an issue first to discuss the scope.

## Development setup

Requirements: Node.js 22 or later, pnpm 12, Python 3.11 or later, and uv.

```bash
git clone https://github.com/ranajahanzaib/local-agent-reliability.git
cd local-agent-reliability
make setup
```

## Checks

Run the checks relevant to your change before opening a pull request:

```bash
make test
make lint
make typecheck
make build
```

The dashboard uses synthetic fixtures unless a real local benchmark run is explicitly configured. Do not present fixture values as measured results. Never commit credentials, private datasets, model weights, or run artifacts containing private prompts or responses.

## Pull requests

- Explain the user-visible change and its motivation.
- Add or update tests for behavior changes.
- Update documentation when commands, configuration, or outputs change.
- Include the relevant check results and note any checks that could not be run.
- Keep changes focused and use clear commit messages.

By submitting a contribution, you agree that it is released under the [MIT License](LICENSE).
