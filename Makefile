.DEFAULT_GOAL := help
.PHONY: help install sync fmt lint typecheck test cov check run clean lock upgrade

help:  ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install sync:  ## Create .venv and install project + dev deps
	uv sync

lock:  ## Refresh uv.lock without installing
	uv lock

upgrade:  ## Upgrade locked dependencies to latest allowed versions
	uv lock --upgrade

fmt:  ## Auto-format and auto-fix lint issues
	uv run ruff format .
	uv run ruff check --fix .

lint:  ## Check formatting and lint rules (no writes)
	uv run ruff format --check .
	uv run ruff check .

typecheck:  ## Run mypy in strict mode
	uv run mypy

test:  ## Run the test suite
	uv run pytest

cov:  ## Run tests with a coverage report
	uv run pytest --cov --cov-report=term-missing

check: lint typecheck test  ## Run everything CI runs

run:  ## Run the CLI (e.g. make run ARGS="Ada")
	uv run hackavc $(ARGS)

clean:  ## Remove build and cache artifacts
	rm -rf dist build .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
