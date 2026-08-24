"""The transport seam.

This is the only module that imports ``slack_sdk``. Everything a caller touches
-- config, severity, message handles, blocks -- is plain stdlib, so swapping the
transport in a test needs no SDK knowledge and no network.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, cast

from slack_sdk import WebClient
from slack_sdk.http_retry.builtin_handlers import RateLimitErrorRetryHandler

from hackavc.slack.blocks import Block
from hackavc.slack.config import SlackConfig
from hackavc.slack.models import MessageRef


class SlackTransport(Protocol):
    """Implement this to fake Slack. Raise to signal a delivery failure."""

    def post_message(
        self,
        *,
        channel: str,
        text: str,
        blocks: Sequence[Block] | None,
        thread_ts: str | None,
    ) -> MessageRef: ...

    def update_message(
        self,
        *,
        channel: str,
        ts: str,
        text: str,
        blocks: Sequence[Block] | None,
    ) -> MessageRef: ...


class WebApiTransport:
    """The real transport: ``slack_sdk.WebClient`` with bounded retries.

    Retries cover rate limits and connection errors only. project-x retried on
    every exception, which meant a permanent HTTP 400 was attempted three times
    for nothing.
    """

    def __init__(self, client: WebClient) -> None:
        self._client = client

    @classmethod
    def from_config(cls, config: SlackConfig) -> WebApiTransport:
        if config.bot_token is None:
            raise ValueError("cannot build a WebApiTransport without a bot token")
        client = WebClient(token=config.bot_token, timeout=config.timeout_seconds)
        # The SDK already installs a ConnectionErrorRetryHandler; adding another
        # would silently double the retries. Rate limits are the gap to fill.
        client.retry_handlers.append(
            RateLimitErrorRetryHandler(max_retry_count=config.max_retries)
        )
        return cls(client)

    def post_message(
        self,
        *,
        channel: str,
        text: str,
        blocks: Sequence[Block] | None,
        thread_ts: str | None,
    ) -> MessageRef:
        response = self._client.chat_postMessage(
            channel=channel,
            text=text,
            blocks=_wire(blocks),
            thread_ts=thread_ts,
            unfurl_links=False,
            unfurl_media=False,
        )
        return _ref(response["channel"], response["ts"])

    def update_message(
        self,
        *,
        channel: str,
        ts: str,
        text: str,
        blocks: Sequence[Block] | None,
    ) -> MessageRef:
        response = self._client.chat_update(
            channel=channel,
            ts=ts,
            text=text,
            blocks=_wire(blocks),
        )
        return _ref(response["channel"], response["ts"])


def _wire(blocks: Sequence[Block] | None) -> list[dict[str, Any]] | None:
    """Hand our TypedDicts to the SDK.

    A TypedDict is a ``dict`` at runtime but is not assignable to
    ``dict[str, Any]`` under mypy's invariance rules, so the one cast we need
    lives here rather than being sprinkled through the call sites.
    """
    if blocks is None:
        return None
    return [cast("dict[str, Any]", block) for block in blocks]


def _ref(channel: object, ts: object) -> MessageRef:
    """``SlackResponse.__getitem__`` is typed ``Any``; strict mypy enables
    ``warn_return_any``, so coerce here rather than at each call site."""
    return MessageRef(channel=str(channel), ts=str(ts))
