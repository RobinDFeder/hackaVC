# hackavc

Add your description here.

## Requirements

- [uv](https://docs.astral.sh/uv/) (`brew install uv`)

uv manages the Python interpreter too — the version in `.python-version`
(3.12) is downloaded automatically, so no system Python setup is needed.

## Getting started

```bash
uv sync              # create .venv and install the project + dev tools
uv run hackavc Ada   # -> Hello, Ada!
```

`uv run` resolves the environment before each command, so you never have to
activate the venv manually. If you prefer to: `source .venv/bin/activate`.

## Common tasks

| Command          | What it does                                |
| ---------------- | ------------------------------------------- |
| `make sync`      | Install/refresh the environment             |
| `make fmt`       | Format and auto-fix lint issues             |
| `make lint`      | Check formatting + lint (no writes)         |
| `make typecheck` | Run mypy in strict mode                     |
| `make test`      | Run the test suite                          |
| `make cov`       | Tests with a coverage report                |
| `make check`     | Everything CI runs                          |
| `make run ARGS=` | Run the CLI, e.g. `make run ARGS="Ada"`     |

Run `make` with no arguments to list targets.

## Managing dependencies

```bash
uv add httpx                 # runtime dependency
uv add --dev pytest-mock     # dev-only dependency
uv remove httpx
uv lock --upgrade            # bump locked versions
```

`uv.lock` is committed — it pins the exact resolution so CI and every machine
install the same thing. Never edit it by hand.

## Layout

```
src/hackavc/
  __init__.py     public API and __version__
  __main__.py     enables `python -m hackavc`
  cli.py          argparse entry point (installed as `hackavc`)
  core.py         the actual logic — keep it importable and testable
  py.typed        PEP 561 marker: ship type hints to consumers
tests/            pytest suite, mirrors the src layout
```

The `src/` layout means tests import the *installed* package, not stray files
in the working directory, so packaging mistakes surface locally instead of
after a release.

## Optional: pre-commit hooks

```bash
uv tool install pre-commit
pre-commit install
```

Runs ruff and keeps `uv.lock` in sync on every commit.

## Building

```bash
uv build     # wheel + sdist into dist/
```
