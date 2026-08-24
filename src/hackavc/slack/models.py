"""Public data types. Deliberately free of any ``slack_sdk`` import."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, TypedDict


class Severity(StrEnum):
    """How loud a message is.

    A uniform traffic-light vocabulary scans far better in a busy channel than a
    mix of unrelated glyphs. Where a specific event deserves its own icon, pass
    ``icon=`` to override just the glyph -- the layout is unchanged.
    """

    CRITICAL = "critical"
    ERROR = "error"
    WARNING = "warning"
    SUCCESS = "success"
    INFO = "info"

    @property
    def emoji(self) -> str:
        """The literal Unicode glyph prefixed to the header."""
        return _EMOJI[self]

    @property
    def word(self) -> str:
        """Spoken-language prefix for the notification fallback.

        A screen reader announces the glyph as "large red circle", which carries
        no meaning, so the fallback text spells the severity out.
        """
        return _WORD[self]


# Literal Unicode rather than :shortcodes:, which do not render in plain_text
# slots unless "emoji": true is also set.
_EMOJI: Final[Mapping[Severity, str]] = {
    Severity.CRITICAL: "\U0001f534",  # red circle
    Severity.ERROR: "\U0001f7e0",  # orange circle
    Severity.WARNING: "\U0001f7e1",  # yellow circle
    Severity.SUCCESS: "\U0001f7e2",  # green circle
    Severity.INFO: "\U0001f535",  # blue circle
}

_WORD: Final[Mapping[Severity, str]] = {
    Severity.CRITICAL: "Critical",
    Severity.ERROR: "Error",
    Severity.WARNING: "Warning",
    Severity.SUCCESS: "Success",
    Severity.INFO: "Info",
}


@dataclass(frozen=True, slots=True)
class Field:
    """One ``*Label*\\nValue`` entry, optionally linked.

    Use this only when a field needs its own URL; a plain ``dict[str, str]`` is
    accepted everywhere a sequence of fields is.
    """

    label: str
    value: str
    url: str | None = None


#: What callers may pass as ``fields=``.
type FieldsInput = Mapping[str, str] | Sequence[Field]


@dataclass(frozen=True, slots=True)
class MessageRef:
    """A handle to a posted message.

    Falsy when nothing was delivered -- Slack disabled, or a send that failed in
    the default non-strict mode -- so callers write ``if not ref:`` rather than
    ``if ref is None or ref.ts is None``. Threading or updating a falsy ref is a
    safe no-op.

    ``channel`` is the *resolved* channel ID that Slack returned (``C0123...``),
    not necessarily the ``#name`` that was passed in; ``chat.update`` needs the
    resolved form.
    """

    channel: str
    ts: str | None = None
    error: str | None = None

    @property
    def delivered(self) -> bool:
        return self.ts is not None

    def __bool__(self) -> bool:
        return self.ts is not None


class SendOptions(TypedDict, total=False):
    """Keyword options shared by every send method (PEP 692).

    Declared once here so the severity wrappers stay one line each while keeping
    full keyword type-checking and editor completion.
    """

    title: str
    channel: str
    fields: FieldsInput
    link_path: str
    link_label: str
    icon: str
    footer: str
    timestamp: datetime
    reply_to: MessageRef
