"""Environment-driven configuration.

A frozen slotted dataclass rather than a Pydantic model: six fields do not
justify a heavyweight dependency, and this imports instantly and type-checks
cleanly under strict mypy.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

DEFAULT_CHANNEL = "#hackavc"
DEFAULT_DASHBOARD_BASE_URL = "http://localhost:3000"
DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_MAX_RETRIES = 3

_TRUTHY = frozenset({"1", "true", "yes", "on"})


@dataclass(frozen=True, slots=True)
class SlackConfig:
    """Everything the service needs.

    Build it with :meth:`from_env` in an application, or directly in tests.
    """

    bot_token: str | None = None
    default_channel: str = DEFAULT_CHANNEL
    dashboard_base_url: str = DEFAULT_DASHBOARD_BASE_URL
    strict: bool = False
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES

    def __post_init__(self) -> None:
        if not self.default_channel.strip():
            raise ValueError("default_channel must not be empty")
        base = self.dashboard_base_url.strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            raise ValueError(
                "dashboard_base_url must start with http:// or https://, "
                f"got {self.dashboard_base_url!r}"
            )
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        object.__setattr__(self, "dashboard_base_url", base)

    @property
    def enabled(self) -> bool:
        """``True`` when a bot token is present. ``False`` means every send is a
        no-op, which is the correct behaviour for a checkout with no ``.env``."""
        return bool(self.bot_token)

    def dashboard_url(self, path: str = "/", **query: str) -> str:
        """Build a deeplink, so no caller ever hardcodes a host or port.

        >>> SlackConfig().dashboard_url("/runs/42")
        'http://localhost:3000/runs/42'
        """
        url = f"{self.dashboard_base_url}/{path.lstrip('/')}"
        return f"{url}?{urlencode(query)}" if query else url

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> SlackConfig:
        """Read configuration from the environment.

        A malformed token is downgraded to "disabled" with a warning rather than
        raised: a typo in ``.env`` must not stop the application from starting.
        """
        source = os.environ if env is None else env
        token = (source.get("SLACK_BOT_TOKEN") or "").strip() or None
        if token is not None and not token.startswith("xox"):
            logger.warning(
                "SLACK_BOT_TOKEN does not look like a Slack bot token "
                "(expected it to start with 'xoxb-'); Slack is disabled"
            )
            token = None
        return cls(
            bot_token=token,
            default_channel=source.get("SLACK_DEFAULT_CHANNEL", DEFAULT_CHANNEL),
            dashboard_base_url=source.get(
                "DASHBOARD_BASE_URL", DEFAULT_DASHBOARD_BASE_URL
            ),
            strict=_flag(source, "SLACK_STRICT", default=False),
            timeout_seconds=_int(
                source, "SLACK_TIMEOUT_SECONDS", default=DEFAULT_TIMEOUT_SECONDS
            ),
            max_retries=_int(source, "SLACK_MAX_RETRIES", default=DEFAULT_MAX_RETRIES),
        )


def _flag(env: Mapping[str, str], key: str, *, default: bool) -> bool:
    raw = env.get(key)
    return default if raw is None else raw.strip().lower() in _TRUTHY


def _int(env: Mapping[str, str], key: str, *, default: int) -> int:
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("%s=%r is not an integer; using %d", key, raw, default)
        return default
