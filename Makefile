.PHONY: setup doctor dev api demo test lint typecheck build
setup:
	pnpm install --frozen-lockfile
	uv sync --locked
doctor:
	uv run agentbench doctor
dev:
	pnpm dev
api:
	uv run agentbench serve
demo:
	pnpm dev
test:
	uv run pytest
lint:
	uv run ruff check apps/api tests
typecheck:
	pnpm typecheck
build:
	pnpm build
