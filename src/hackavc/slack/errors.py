"""Exceptions raised by the Slack integration.

``slack_sdk`` exceptions are always caught and wrapped, so callers never need to
import anything from the SDK to write an ``except`` clause.
"""

from __future__ import annotations


class SlackError(RuntimeError):
    """A Slack delivery failed.

    Only ever raised when strict mode is on (``SLACK_STRICT=1``). In the default
    configuration failures are logged and returned as a falsy
    :class:`~hackavc.slack.models.MessageRef` instead.
    """

    def __init__(
        self,
        message: str,
        *,
        channel: str,
        slack_error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.channel = channel
        self.slack_error_code = slack_error_code


class SlackDisabledError(SlackError):
    """Strict mode is on but no usable bot token was configured.

    Raised at construction time, never from a send — a missing token is a startup
    misconfiguration, and surfacing it later would defeat the point of strict mode.
    """


class PayloadTooLarge(ValueError):
    """A payload exceeds a hard Slack limit.

    :func:`~hackavc.slack.blocks.build_message` is designed never to trip this.
    It is the documented boundary for :func:`~hackavc.slack.blocks.raw_block`.
    """
