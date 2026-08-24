"""The service the rest of the application talks to.

Modelled on project-x's ``SlackNotificationChannel``: construct once, inject it,
call methods. The one structural difference is that the token and default
channel live on the instance rather than being passed to every ``send`` --
project-x threaded a config through because it was multi-tenant, and we are not.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from functools import cache
from typing import Unpack

from slack_sdk.errors import SlackApiError, SlackClientError

from hackavc.slack.blocks import DEFAULT_LINK_LABEL, Block, build_message
from hackavc.slack.config import SlackConfig
from hackavc.slack.errors import SlackDisabledError, SlackError
from hackavc.slack.models import (
    FieldsInput,
    MessageRef,
    SendOptions,
    Severity,
)
from hackavc.slack.transport import SlackTransport, WebApiTransport

logger = logging.getLogger(__name__)

_FAILURES = (SlackApiError, SlackClientError, OSError)


class SlackService:
    """Outbound Slack notifications.

    Sends never raise by default: a failure is logged and returned as a falsy
    :class:`MessageRef`. Set ``SLACK_STRICT=1`` to have them raise
    :class:`SlackError` instead. With no token configured the service still
    constructs and every send is a silent no-op, so an application runs
    unmodified on a checkout with no ``.env``.
    """

    def __init__(self, config: SlackConfig, transport: SlackTransport | None) -> None:
        self._config = config
        self._transport = transport
        if transport is None:
            logger.info(
                "Slack notifications are disabled (no SLACK_BOT_TOKEN); "
                "sends will be no-ops"
            )

    @classmethod
    def from_config(cls, config: SlackConfig) -> SlackService:
        """Build a service, wiring the real transport when a token is present."""
        if not config.enabled:
            if config.strict:
                raise SlackDisabledError(
                    "SLACK_STRICT is set but no usable SLACK_BOT_TOKEN was found",
                    channel=config.default_channel,
                )
            return cls(config, None)
        return cls(config, WebApiTransport.from_config(config))

    # -------------------------------------------------------------- state

    @property
    def enabled(self) -> bool:
        """Whether messages will actually be delivered."""
        return self._transport is not None

    def dashboard_url(self, path: str = "/", **query: str) -> str:
        """Build a deeplink without knowing the host or port."""
        return self._config.dashboard_url(path, **query)

    # -------------------------------------------------------------- sending

    def send(
        self,
        text: str,
        *,
        severity: Severity = Severity.INFO,
        title: str | None = None,
        channel: str | None = None,
        fields: FieldsInput | None = None,
        link_path: str | None = None,
        link_label: str = DEFAULT_LINK_LABEL,
        icon: str | None = None,
        footer: str | None = None,
        timestamp: datetime | None = None,
        reply_to: MessageRef | None = None,
    ) -> MessageRef:
        """Post a formatted Block Kit message.

        The workhorse. Prefer :meth:`info` and friends unless the severity is
        computed, as in ``severity=ERROR if failed else SUCCESS``.
        """
        payload = build_message(
            text,
            severity=severity,
            title=title,
            fields=fields,
            link_url=self.dashboard_url(link_path) if link_path is not None else None,
            link_label=link_label,
            icon=icon,
            footer=footer,
            timestamp=timestamp,
        )
        return self._deliver(
            channel=channel or self._config.default_channel,
            text=payload["text"],
            blocks=payload["blocks"],
            reply_to=reply_to,
        )

    def info(self, text: str, **options: Unpack[SendOptions]) -> MessageRef:
        return self.send(text, severity=Severity.INFO, **options)

    def success(self, text: str, **options: Unpack[SendOptions]) -> MessageRef:
        return self.send(text, severity=Severity.SUCCESS, **options)

    def warning(self, text: str, **options: Unpack[SendOptions]) -> MessageRef:
        return self.send(text, severity=Severity.WARNING, **options)

    def error(self, text: str, **options: Unpack[SendOptions]) -> MessageRef:
        return self.send(text, severity=Severity.ERROR, **options)

    def critical(self, text: str, **options: Unpack[SendOptions]) -> MessageRef:
        return self.send(text, severity=Severity.CRITICAL, **options)

    def send_text(
        self,
        text: str,
        *,
        channel: str | None = None,
        reply_to: MessageRef | None = None,
    ) -> MessageRef:
        """Post plain mrkdwn with no blocks -- log lines, thread chatter, code
        blocks, anything a header and a glyph would only clutter."""
        return self._deliver(
            channel=channel or self._config.default_channel,
            text=text,
            blocks=None,
            reply_to=reply_to,
        )

    def send_blocks(
        self,
        blocks: Sequence[Block],
        *,
        text: str,
        channel: str | None = None,
        reply_to: MessageRef | None = None,
    ) -> MessageRef:
        """Post hand-built Block Kit.

        The escape hatch. Without it, anyone needing an unusual layout would
        reach past this service into ``WebClient`` and the abstraction would stop
        being worth having. ``text`` is the required notification fallback.
        """
        return self._deliver(
            channel=channel or self._config.default_channel,
            text=text,
            blocks=blocks,
            reply_to=reply_to,
        )

    def update(
        self,
        ref: MessageRef,
        text: str,
        *,
        severity: Severity = Severity.INFO,
        title: str | None = None,
        fields: FieldsInput | None = None,
        link_path: str | None = None,
        link_label: str = DEFAULT_LINK_LABEL,
        icon: str | None = None,
        footer: str | None = None,
        timestamp: datetime | None = None,
        blocks: Sequence[Block] | None = None,
    ) -> MessageRef:
        """Edit a message in place -- "Run started" becoming "Run finished".

        A no-op returning ``ref`` unchanged when the original was never
        delivered, so callers need no guard.
        """
        if self._transport is None or ref.ts is None:
            return ref
        if blocks is not None:
            payload_text, payload_blocks = text, list(blocks)
        else:
            payload = build_message(
                text,
                severity=severity,
                title=title,
                fields=fields,
                link_url=(
                    self.dashboard_url(link_path) if link_path is not None else None
                ),
                link_label=link_label,
                icon=icon,
                footer=footer,
                timestamp=timestamp,
            )
            payload_text, payload_blocks = payload["text"], payload["blocks"]
        try:
            return self._transport.update_message(
                channel=ref.channel,
                ts=ref.ts,
                text=payload_text,
                blocks=payload_blocks,
            )
        except _FAILURES as exc:
            return self._fail(exc, channel=ref.channel)

    # ------------------------------------------------------------ internals

    def _deliver(
        self,
        *,
        channel: str,
        text: str,
        blocks: Sequence[Block] | None,
        reply_to: MessageRef | None,
    ) -> MessageRef:
        if self._transport is None:
            logger.debug("Slack disabled, dropping message to %s: %s", channel, text)
            return MessageRef(channel=channel, error="slack disabled")
        try:
            return self._transport.post_message(
                channel=channel,
                text=text,
                blocks=blocks,
                thread_ts=reply_to.ts if reply_to is not None else None,
            )
        except _FAILURES as exc:
            return self._fail(exc, channel=channel)

    def _fail(self, exc: Exception, *, channel: str) -> MessageRef:
        code = _error_code(exc)
        message = f"Slack delivery to {channel} failed: {exc}"
        if self._config.strict:
            raise SlackError(message, channel=channel, slack_error_code=code) from exc
        logger.warning(message, exc_info=exc)
        return MessageRef(channel=channel, error=str(exc))


def _error_code(exc: Exception) -> str | None:
    """Pull Slack's machine-readable error slug out of a failure, if there is one.

    ``SlackApiError.response`` is a ``SlackResponse`` in normal use but a plain
    dict in others, and this runs on the failure path -- where an AttributeError
    would replace a useful warning with a crash.
    """
    if not isinstance(exc, SlackApiError):
        return None
    response: object = exc.response
    data: object = getattr(response, "data", response)
    if not isinstance(data, dict):
        return None
    raw: object = data.get("error")
    return None if raw is None else str(raw)


@cache
def get_slack_service() -> SlackService:
    """The process-wide service, built from the environment on first call.

    A zero-argument cached factory is the closest Python analogue to a Spring
    singleton bean, and it is exactly the shape ``fastapi.Depends`` wants -- so
    the same function serves a web app, a script and a REPL, with no framework
    import inside this package.

    Application code should accept ``slack: SlackService`` as a parameter and let
    the composition root call this once. Tests reset it with
    ``get_slack_service.cache_clear()``.
    """
    return SlackService.from_config(SlackConfig.from_env())
