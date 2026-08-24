# hackavc

## Business context

The idea is to build an AI agent for VC due diligence that automatically
surfaces startup investment risks.

It applies different checks depending on company maturity:

| Tier   | Stage         |
| ------ | ------------- |
| Bronze | Pre-seed      |
| Silver | Seed–Series A |
| Gold   | Series B+     |

The agent investigates founders, competitors, financials, traction, customer
concentration, runway, legal/regulatory issues, and governance signals.

Rather than replacing VC judgment, it acts as an automated **red-flag layer**,
identifying what investors should investigate further.

As companies mature, the checks shift from team/market risk → traction quality
→ financial/governance risk.

## Stack

- Python 3.12, managed with [uv](https://docs.astral.sh/uv/) (`uv.lock` is committed).
- FastAPI + SQLAlchemy 2.0 (async) + asyncpg.
- Postgres, run locally via `docker compose up`.
- ruff (format + lint), mypy in strict mode, pytest.

## Layout

```
src/hackavc/
  api.py        FastAPI app factory, routes, lifespan
  db.py         Database class: engine, sessions, ping, create_all
  models.py     SQLAlchemy ORM models
  schemas.py    Pydantic request/response models
  settings.py   env-driven configuration
  cli.py        argparse entry point (installed as `hackavc`)
  core.py       plain logic — keep it importable and testable
tests/          pytest suite, mirrors the src layout
```

## Working on this repo

- `make check` runs exactly what CI runs (lint + typecheck + tests). Run it
  before opening a PR.
- `make up` starts Postgres + the API; `make down` stops them.
- Tests must not need a live Postgres — the API suite runs against SQLite via
  a `Settings` override, so CI stays dependency-free.
- Schema is created at startup with `Base.metadata.create_all`. If migrations
  become necessary, add Alembic rather than hand-editing tables.
- Configuration goes through `settings.py`, never `os.environ` at call sites,
  so the same image runs in Compose and in prod.
