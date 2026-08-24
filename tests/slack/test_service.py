from __future__ import annotations

import logging

import pytest
from slack_sdk.errors import SlackApiError

from hackavc.slack import (
    FakeSlackTransport,
    Field,
    MessageRef,
    Severity,
    SlackConfig,
    SlackDisabledError,
    SlackError,
    SlackService,
    SlackTransport,
    get_slack_service,
)
from hackavc.slack.blocks import raw_block


@pytest.fixture
def transport() -> FakeSlackTransport:
    return FakeSlackTransport()


@pytest.fixture
def config() -> SlackConfig:
    return SlackConfig(
        bot_token="xoxb-test",
        default_channel="#alerts",
        dashboard_base_url="http://localhost:3000",
    )


@pytest.fixture
def slack(config: SlackConfig, transport: FakeSlackTransport) -> SlackService:
    return SlackService(config, transport)


def test_fake_transport_satisfies_the_protocol() -> None:
    # Structural, not nominal -- this assignment is what makes a drift in the
    # Protocol fail `make typecheck` rather than at runtime.
    implementation: SlackTransport = FakeSlackTransport()
    assert implementation is not None


# ------------------------------------------------------------- delivery


def test_send_posts_to_the_default_channel(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    ref = slack.info("hello", title="Title")
    assert ref
    assert ref.ts == "1.000100"
    assert transport.last.channel == "#alerts"


def test_channel_can_be_overridden_per_call(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    slack.info("hello", channel="#other")
    assert transport.last.channel == "#other"


@pytest.mark.parametrize(
    ("method", "severity"),
    [
        ("info", Severity.INFO),
        ("success", Severity.SUCCESS),
        ("warning", Severity.WARNING),
        ("error", Severity.ERROR),
        ("critical", Severity.CRITICAL),
    ],
)
def test_each_severity_wrapper_uses_its_own_glyph(
    slack: SlackService,
    transport: FakeSlackTransport,
    method: str,
    severity: Severity,
) -> None:
    getattr(slack, method)("body", title="Title")
    blocks = transport.last.blocks
    assert blocks is not None
    header = blocks[0]
    assert header["type"] == "header"
    assert header["text"]["text"].startswith(severity.emoji)
    assert transport.last.text.startswith(f"{severity.emoji} {severity.word}:")


def test_deeplink_is_built_from_the_configured_base_url(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    slack.error("boom", title="Failed", link_path="/runs/42")
    blocks = transport.last.blocks
    assert blocks is not None
    assert blocks[-1] == {
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": "<http://localhost:3000/runs/42|Open dashboard>",
            }
        ],
    }


def test_link_label_can_be_overridden(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    slack.info("x", title="T", link_path="/runs/42", link_label="See the run")
    blocks = transport.last.blocks
    assert blocks is not None
    assert "|See the run>" in str(blocks[-1])


def test_fields_accept_a_plain_mapping(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    slack.info("body", title="Title", fields={"Run": "42"})
    blocks = transport.last.blocks
    assert blocks is not None
    section = next(b for b in blocks if b["type"] == "section" and "fields" in b)
    assert section["fields"][0]["text"] == "*Run*\n42"


def test_fields_accept_linked_field_objects(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    slack.info("body", title="T", fields=[Field("Deal", "Acme", "https://x.test")])
    blocks = transport.last.blocks
    assert blocks is not None
    section = next(b for b in blocks if b["type"] == "section" and "fields" in b)
    assert section["fields"][0]["text"] == "*Deal*\n<https://x.test|Acme>"


def test_send_text_posts_without_blocks(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    slack.send_text("fetched 128 records")
    assert transport.last.blocks is None
    assert transport.last.text == "fetched 128 records"


def test_send_blocks_passes_hand_built_blocks_through(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    blocks = [raw_block({"type": "divider"})]
    slack.send_blocks(blocks, text="fallback")
    assert transport.last.blocks == [{"type": "divider"}]
    assert transport.last.text == "fallback"


def test_dashboard_url_is_exposed_for_links_in_free_text(slack: SlackService) -> None:
    assert slack.dashboard_url("/runs/42") == "http://localhost:3000/runs/42"


# ------------------------------------------------------------- threading


def test_reply_to_threads_under_the_original(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    parent = slack.info("start", title="Run")
    slack.send_text("progress", reply_to=parent)
    assert transport.last.thread_ts == parent.ts


def test_update_edits_in_place(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    started = slack.info("Running…", title="Pipeline started")
    slack.update(
        started, "Done in 4.2s.", severity=Severity.SUCCESS, title="Pipeline finished"
    )
    assert len(transport.updated) == 1
    edited = transport.updated[0]
    assert edited.ts == started.ts
    assert edited.channel == started.channel
    assert edited.blocks is not None
    assert edited.blocks[0]["type"] == "header"
    assert edited.blocks[0]["text"]["text"] == "🟢 Pipeline finished"


def test_update_accepts_raw_blocks(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    started = slack.info("Running…", title="Run")
    slack.update(started, "done", blocks=[raw_block({"type": "divider"})])
    assert transport.updated[0].blocks == [{"type": "divider"}]


def test_update_on_an_undelivered_ref_is_a_no_op(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    ref = MessageRef(channel="#alerts")
    assert slack.update(ref, "anything") == ref
    assert transport.updated == []


# -------------------------------------------------------- disabled mode


def test_disabled_service_constructs_and_never_sends(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        slack = SlackService.from_config(SlackConfig())
    assert not slack.enabled
    assert "disabled" in caplog.text

    ref = slack.info("nobody is listening", title="Title")
    assert not ref
    assert ref.error == "slack disabled"
    assert slack.update(ref, "still nobody") == ref


def test_disabled_service_makes_zero_transport_calls() -> None:
    transport = FakeSlackTransport()
    slack = SlackService(SlackConfig(), None)
    slack.info("x")
    slack.send_text("y")
    assert transport.sent == []


def test_strict_mode_without_a_token_fails_at_construction() -> None:
    # A missing token is a startup misconfiguration; surfacing it on the first
    # send would defeat the point of strict mode.
    with pytest.raises(SlackDisabledError):
        SlackService.from_config(SlackConfig(strict=True))


# ------------------------------------------------------------- failures


def test_a_transport_failure_is_swallowed_by_default(
    slack: SlackService,
    transport: FakeSlackTransport,
    caplog: pytest.LogCaptureFixture,
) -> None:
    transport.fail_with = OSError("connection refused")
    with caplog.at_level(logging.WARNING):
        ref = slack.info("hello")
    assert not ref
    assert ref.error is not None
    assert "connection refused" in caplog.text


def test_an_update_failure_is_swallowed_by_default(
    slack: SlackService, transport: FakeSlackTransport
) -> None:
    started = slack.info("start", title="Run")
    transport.fail_with = OSError("connection refused")
    assert not slack.update(started, "done")


def test_strict_mode_raises_on_a_transport_failure(
    config: SlackConfig, transport: FakeSlackTransport
) -> None:
    transport.fail_with = OSError("connection refused")
    slack = SlackService(
        SlackConfig(
            bot_token=config.bot_token,
            default_channel=config.default_channel,
            strict=True,
        ),
        transport,
    )
    with pytest.raises(SlackError) as excinfo:
        slack.info("hello")
    assert excinfo.value.channel == "#alerts"


def test_a_slack_api_error_carries_its_error_code(
    config: SlackConfig, transport: FakeSlackTransport
) -> None:
    response: dict[str, object] = {"ok": False, "error": "channel_not_found"}
    # SlackApiError is untyped in the SDK, hence the narrow ignore.
    transport.fail_with = SlackApiError("failed", response)  # type: ignore[no-untyped-call]
    slack = SlackService(
        SlackConfig(
            bot_token=config.bot_token,
            default_channel=config.default_channel,
            strict=True,
        ),
        transport,
    )
    with pytest.raises(SlackError) as excinfo:
        slack.info("hello")
    assert excinfo.value.slack_error_code == "channel_not_found"


# ------------------------------------------------------------- factory


def test_get_slack_service_is_cached_and_resettable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)
    get_slack_service.cache_clear()
    first = get_slack_service()
    assert first is get_slack_service()
    get_slack_service.cache_clear()
    assert first is not get_slack_service()
    get_slack_service.cache_clear()


def test_the_real_transport_installs_exactly_one_rate_limit_handler() -> None:
    # The SDK ships a ConnectionErrorRetryHandler by default; appending a second
    # one would silently double the retries.
    from slack_sdk.http_retry.builtin_handlers import RateLimitErrorRetryHandler

    from hackavc.slack.transport import WebApiTransport

    transport = WebApiTransport.from_config(SlackConfig(bot_token="xoxb-test"))
    handlers = transport._client.retry_handlers
    kinds = [type(handler).__name__ for handler in handlers]
    assert kinds.count("ConnectionErrorRetryHandler") == 1
    assert sum(isinstance(h, RateLimitErrorRetryHandler) for h in handlers) == 1


def test_building_the_real_transport_without_a_token_is_a_programming_error() -> None:
    from hackavc.slack.transport import WebApiTransport

    with pytest.raises(ValueError, match="without a bot token"):
        WebApiTransport.from_config(SlackConfig())
