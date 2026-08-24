from __future__ import annotations

import logging

import pytest

from hackavc.slack.config import SlackConfig


def test_defaults_are_a_working_disabled_configuration() -> None:
    config = SlackConfig()
    assert not config.enabled
    assert config.default_channel == "#hackavc"
    assert config.dashboard_base_url == "http://localhost:3000"


def test_dashboard_url_joins_without_doubling_slashes() -> None:
    config = SlackConfig(dashboard_base_url="http://localhost:3000/")
    assert config.dashboard_url("/runs/42") == "http://localhost:3000/runs/42"
    assert config.dashboard_url("runs/42") == "http://localhost:3000/runs/42"


def test_dashboard_url_encodes_query_parameters() -> None:
    config = SlackConfig()
    assert config.dashboard_url("/search", q="a b&c") == (
        "http://localhost:3000/search?q=a+b%26c"
    )


@pytest.mark.parametrize("base", ["localhost:3000", "ftp://x.test", ""])
def test_a_dashboard_url_without_a_usable_scheme_is_rejected(base: str) -> None:
    with pytest.raises(ValueError, match="must start with"):
        SlackConfig(dashboard_base_url=base)


def test_a_blank_channel_is_rejected() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        SlackConfig(default_channel="  ")


def test_a_nonpositive_timeout_is_rejected() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        SlackConfig(timeout_seconds=0)


def test_from_env_reads_every_key() -> None:
    config = SlackConfig.from_env(
        {
            "SLACK_BOT_TOKEN": "xoxb-abc",
            "SLACK_DEFAULT_CHANNEL": "#alerts",
            "DASHBOARD_BASE_URL": "https://app.test",
            "SLACK_STRICT": "yes",
            "SLACK_TIMEOUT_SECONDS": "30",
            "SLACK_MAX_RETRIES": "5",
        }
    )
    assert config.bot_token == "xoxb-abc"
    assert config.default_channel == "#alerts"
    assert config.dashboard_base_url == "https://app.test"
    assert config.strict
    assert config.timeout_seconds == 30
    assert config.max_retries == 5
    assert config.enabled


def test_from_env_with_an_empty_environment_is_disabled_not_broken() -> None:
    assert not SlackConfig.from_env({}).enabled


def test_a_malformed_token_disables_slack_rather_than_raising(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # A typo in .env must not stop the application from starting.
    with caplog.at_level(logging.WARNING):
        config = SlackConfig.from_env({"SLACK_BOT_TOKEN": "definitely-not-a-token"})
    assert not config.enabled
    assert "does not look like a Slack bot token" in caplog.text


def test_a_nonnumeric_timeout_falls_back_to_the_default(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        config = SlackConfig.from_env({"SLACK_TIMEOUT_SECONDS": "soon"})
    assert config.timeout_seconds == 10
    assert "is not an integer" in caplog.text


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on"])
def test_truthy_flag_spellings(raw: str) -> None:
    assert SlackConfig.from_env({"SLACK_STRICT": raw}).strict


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", ""])
def test_falsy_flag_spellings(raw: str) -> None:
    assert not SlackConfig.from_env({"SLACK_STRICT": raw}).strict
