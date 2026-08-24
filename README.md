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
  slack/          outbound Slack notifications (see below)
tests/            pytest suite, mirrors the src layout
slack/            Slack app manifest
```

The `src/` layout means tests import the *installed* package, not stray files
in the working directory, so packaging mistakes surface locally instead of
after a release.

## Slack notifications

`hackavc.slack` posts formatted messages to Slack. It is **outbound only** — a
bot token and `chat.postMessage`. No incoming webhooks, no Events API, no slash
commands, no interactivity endpoint, so it needs no public URL and no tunnel.

### Setup

1. Create the app at <https://api.slack.com/apps> → *From an app manifest*, and
   paste in [`slack/manifest.yaml`](slack/manifest.yaml).
2. Install it to the workspace and copy the Bot User OAuth Token (`xoxb-…`).
3. `cp .env.example .env` and set `SLACK_BOT_TOKEN`.
4. Run anything that sends with `uv run --env-file .env …`.

**None of this is required to start the app.** With no token configured the
service still constructs and every send is a silent no-op, so a fresh checkout
with no `.env` runs end to end.

### Use

Build the service once at the composition root and pass it down. Domain code
should take `slack: SlackService` as a parameter rather than calling the factory,
so it stays testable.

```python
from hackavc.slack import Severity, SlackService, get_slack_service


def run_pipeline(slack: SlackService, run_id: str) -> None:
    started = slack.info(
        "Ingesting deal flow…",
        title="Pipeline started",
        fields={"Run": run_id},
        link_path=f"/runs/{run_id}",  # -> DASHBOARD_BASE_URL/runs/<id>
    )
    slack.send_text("fetched 128 records", reply_to=started)  # threaded reply
    slack.update(  # edit in place
        started,
        "Done in 4.2s.",
        severity=Severity.SUCCESS,
        title="Pipeline finished",
        fields={"Run": run_id, "Records": "128"},
    )


def main() -> int:
    run_pipeline(get_slack_service(), run_id="42")
    return 0
```

`get_slack_service()` is a cached zero-argument factory, so it also works
directly as a FastAPI dependency:

```python
SlackDep = Annotated[SlackService, Depends(get_slack_service)]
```

Use `def` endpoints rather than `async def` — sends are blocking. If you need a
send off the request path, wrap it: `await asyncio.to_thread(slack.info, …)`.

### Methods

| Method | What it does |
| --- | --- |
| `info` `success` `warning` `error` `critical` | send at that severity — the common path |
| `send(text, severity=…)` | same, when the severity is computed |
| `send_text(text)` | plain mrkdwn, no blocks — log lines, thread chatter |
| `send_blocks(blocks, text=…)` | hand-built Block Kit escape hatch |
| `update(ref, …)` | edit a message in place |
| `dashboard_url(path, **query)` | build a deeplink without hardcoding the host |
| `enabled` | whether sends will actually be delivered |

Every send takes `title`, `channel`, `fields`, `link_path`, `link_label`, `icon`,
`footer`, `timestamp` and `reply_to`. `fields` is a plain `{"Label": "value"}`
mapping, rendered as Slack's two-column layout; pass `Field(label, value, url)`
objects instead when a field needs its own link.

### Failure behaviour

Sends **never raise by default**. A failure is logged at WARNING and returned as
a falsy `MessageRef`:

```python
ref = slack.error("deploy failed", title="CI")
if not ref:
    ...  # nothing was delivered; ref.error says why
```

Set `SLACK_STRICT=1` to raise `SlackError` instead. Rate limits and connection
errors are retried; permanent errors such as a 400 are not.

### Testing your own code

`FakeSlackTransport` ships with the package, so no network or mocking is needed:

```python
from hackavc.slack import FakeSlackTransport, SlackConfig, SlackService

transport = FakeSlackTransport()
slack = SlackService(SlackConfig(bot_token="xoxb-test"), transport)

slack.success("done", title="Job")
assert transport.last.blocks[0]["text"]["text"] == "🟢 Job"
```

Set `transport.fail_with = OSError("boom")` to exercise the failure path.

### Formatting notes

Messages are a header, an optional body, two-column fields, and a footer holding
the deeplink and a timestamp that Slack localises to each viewer. Caller text is
escaped and truncated to Slack's limits automatically, so a stack trace or a
company name containing `&` cannot produce an `invalid_blocks` rejection. Every
message also carries a plain-text fallback, which is what a phone lock screen and
a screen reader actually read.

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
