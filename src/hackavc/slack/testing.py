"""An in-memory transport for tests.

Shipped in ``src`` rather than ``tests`` on purpose: it is type-checked under the
same strict settings as the rest of the package, and it is importable by whoever
is writing the application code, so their tests can assert on Slack output
without a network or a fixture of their own.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import count

from hackavc.slack.blocks import Block
from hackavc.slack.models import MessageRef


@dataclass(frozen=True, slots=True)
class SentMessage:
    """One captured delivery."""

    channel: str
    text: str
    blocks: list[Block] | None
    thread_ts: str | None
    ts: str


@dataclass(slots=True)
class FakeSlackTransport:
    """Records deliveries instead of performing them.

    Structurally satisfies :class:`~hackavc.slack.transport.SlackTransport` --
    no inheritance, no registration. Set :attr:`fail_with` to exercise the
    failure policy.
    """

    sent: list[SentMessage] = field(default_factory=list)
    updated: list[SentMessage] = field(default_factory=list)
    fail_with: Exception | None = None
    _seq: count[int] = field(default_factory=lambda: count(1))

    @property
    def last(self) -> SentMessage:
        """The most recent delivery. Raises ``IndexError`` if nothing was sent."""
        return self.sent[-1]

    def post_message(
        self,
        *,
        channel: str,
        text: str,
        blocks: Sequence[Block] | None,
        thread_ts: str | None,
    ) -> MessageRef:
        if self.fail_with is not None:
            raise self.fail_with
        ts = f"{next(self._seq)}.000100"
        self.sent.append(
            SentMessage(
                channel=channel,
                text=text,
                blocks=list(blocks) if blocks is not None else None,
                thread_ts=thread_ts,
                ts=ts,
            )
        )
        return MessageRef(channel=channel, ts=ts)

    def update_message(
        self,
        *,
        channel: str,
        ts: str,
        text: str,
        blocks: Sequence[Block] | None,
    ) -> MessageRef:
        if self.fail_with is not None:
            raise self.fail_with
        self.updated.append(
            SentMessage(
                channel=channel,
                text=text,
                blocks=list(blocks) if blocks is not None else None,
                thread_ts=None,
                ts=ts,
            )
        )
        return MessageRef(channel=channel, ts=ts)
