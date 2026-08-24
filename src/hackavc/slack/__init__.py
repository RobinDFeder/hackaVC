"""Slack notifications for hackaVC.

Outbound only: a bot token and ``chat.postMessage``. No incoming webhooks, no
Events API, no slash commands, no interactivity endpoint.

Typical use -- build the service once at the composition root, pass it down::

    from hackavc.slack import SlackService, get_slack_service


    def run_pipeline(slack: SlackService, run_id: str) -> None:
        started = slack.info(
            "Ingesting deal flow…",
            title="Pipeline started",
            fields={"Run": run_id},
            link_path=f"/runs/{run_id}",
        )
        slack.update(
            started,
            "Done in 4.2s.",
            severity=Severity.SUCCESS,
            title="Pipeline finished",
        )


    def main() -> int:
        run_pipeline(get_slack_service(), run_id="42")
        return 0

With no ``SLACK_BOT_TOKEN`` set the service still constructs and every send is a
silent no-op, so this runs end to end on a checkout with no ``.env``.
"""

from __future__ import annotations

from hackavc.slack.blocks import (
    Block,
    MessagePayload,
    build_message,
    raw_block,
    validate,
)
from hackavc.slack.config import SlackConfig
from hackavc.slack.errors import (
    PayloadTooLarge,
    SlackDisabledError,
    SlackError,
)
from hackavc.slack.models import (
    Field,
    FieldsInput,
    MessageRef,
    SendOptions,
    Severity,
)
from hackavc.slack.service import SlackService, get_slack_service
from hackavc.slack.testing import FakeSlackTransport, SentMessage
from hackavc.slack.transport import SlackTransport, WebApiTransport

__all__ = [
    "Block",
    "FakeSlackTransport",
    "Field",
    "FieldsInput",
    "MessagePayload",
    "MessageRef",
    "PayloadTooLarge",
    "SendOptions",
    "SentMessage",
    "Severity",
    "SlackConfig",
    "SlackDisabledError",
    "SlackError",
    "SlackService",
    "SlackTransport",
    "WebApiTransport",
    "build_message",
    "get_slack_service",
    "raw_block",
    "validate",
]
