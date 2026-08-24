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

## Running the stack

Postgres and the API both run under Compose:

```bash
cp .env.example .env    # optional — defaults work as-is
docker compose up --build
```

- API: <http://localhost:8000> (docs at `/docs`)
- Health check: <http://localhost:8000/health> — reports `database: up` once
  the API has connected to Postgres
- Postgres: `localhost:5432`, database/user/password all `hackavc`

The API waits for Postgres to accept connections, then creates any missing
tables at startup. Data lives in the `postgres-data` volume and survives
`docker compose down`; add `-v` to wipe it.

Quick smoke test once the stack is up:

```bash
curl localhost:8000/health
curl -X POST localhost:8000/items -H 'content-type: application/json' -d '{"name":"Acme"}'
curl localhost:8000/items
```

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
| `make up`        | Start Postgres + API under Compose          |
| `make down`      | Stop the stack (`ARGS=-v` also drops data)  |
| `make logs`      | Follow the stack logs                       |
| `make psql`      | psql shell against the Compose database     |
| `make serve`     | Run the API on the host with reload         |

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
  api.py          FastAPI app factory, routes, startup/shutdown
  db.py           engine, session factory, readiness probe, create_all
  models.py       SQLAlchemy ORM models
  schemas.py      Pydantic request/response models
  settings.py     env-driven configuration
  cli.py          argparse entry point (installed as `hackavc`)
  core.py         the actual logic — keep it importable and testable
  py.typed        PEP 561 marker: ship type hints to consumers
tests/            pytest suite, mirrors the src layout
Dockerfile        multi-stage uv build for the API image
docker-compose.yml  Postgres + API for local development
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
