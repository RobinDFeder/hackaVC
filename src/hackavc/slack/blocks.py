"""Block Kit construction.

Blocks are modelled as ``TypedDict``\\ s, so the value *is* the JSON that goes on
the wire: ``json.dumps`` works directly, and a golden test compares with ``==``
against a literal that reads exactly like Block Kit Builder output. The
``slack_sdk.models.blocks`` classes were rejected because their validators
*raise* on overflow, whereas everything here truncates -- a formatter that throws
turns an alert into a second incident.

Two strict-mypy notes for anyone extending this module:

* ``list`` is invariant, so ``[header(...), section_text(...)]`` infers
  ``list[HeaderBlock | SectionBlock]``, which is *not* assignable to
  ``list[Block]``. Seed with ``blocks: list[Block] = []`` and ``append``.
* TypedDict literals must be written inline; ``dict(type="header", ...)`` does
  not narrow to a TypedDict.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from itertools import batched
from typing import Literal, NotRequired, TypedDict, cast

from hackavc.slack import limits
from hackavc.slack.errors import PayloadTooLarge
from hackavc.slack.models import Field, FieldsInput, Severity
from hackavc.slack.text import (
    Escaped,
    collapse,
    date_token,
    escape,
    fit,
    link,
    markup,
)

DEFAULT_LINK_LABEL = "Open dashboard"


class PlainText(TypedDict):
    type: Literal["plain_text"]
    text: str
    emoji: bool


class MrkdwnText(TypedDict):
    type: Literal["mrkdwn"]
    text: str


class HeaderBlock(TypedDict):
    type: Literal["header"]
    text: PlainText


class SectionBlock(TypedDict):
    type: Literal["section"]
    text: NotRequired[MrkdwnText]
    fields: NotRequired[list[MrkdwnText]]


class ContextBlock(TypedDict):
    type: Literal["context"]
    elements: list[MrkdwnText]


class DividerBlock(TypedDict):
    type: Literal["divider"]


type Block = HeaderBlock | SectionBlock | ContextBlock | DividerBlock


class MessagePayload(TypedDict):
    """Everything ``chat.postMessage`` needs, bar the channel."""

    text: str
    blocks: list[Block]


# --------------------------------------------------------------- primitives


def plain(text: Escaped) -> PlainText:
    """A ``plain_text`` object. ``emoji`` is always explicit, so golden payloads
    stay byte-stable if Slack ever changes the default."""
    return {"type": "plain_text", "text": str(text), "emoji": True}


def mrkdwn(text: Escaped) -> MrkdwnText:
    return {"type": "mrkdwn", "text": str(text)}


def header(title: str, *, icon: str) -> HeaderBlock:
    """A header block. ``header.text`` must be ``plain_text`` -- mrkdwn there is
    rejected outright by Slack, and ``*bold*`` would render literally."""
    budget = limits.HEADER_TEXT_MAX - len(icon) - 1
    body = fit(collapse(title), budget)
    return {"type": "header", "text": plain(markup(f"{icon} {body}"))}


def section_text(body: str, *, prefix: str = "") -> SectionBlock:
    budget = limits.SECTION_TEXT_MAX - len(prefix)
    return {"type": "section", "text": mrkdwn(markup(prefix + fit(body, budget)))}


def field_object(field: Field) -> MrkdwnText:
    """One ``*Label*\\nValue`` entry, rendered two-up by Slack."""
    label = fit(field.label, limits.FIELD_LABEL_MAX)
    overhead = len(label) + 3  # two asterisks and a newline
    budget = limits.FIELD_TEXT_MAX - overhead
    value = (
        link(field.url, field.value, budget=budget)
        if field.url
        else fit(field.value, budget)
    )
    return mrkdwn(markup(f"*{label}*\n{value}"))


def section_fields(fields: Sequence[Field]) -> list[SectionBlock]:
    """Chunk fields across as many section blocks as Slack's limit of ten
    per section requires, preserving order."""
    return [
        {"type": "section", "fields": [field_object(f) for f in batch]}
        for batch in batched(fields, limits.FIELDS_PER_SECTION)
    ]


def context_footer(
    *,
    note: str | None = None,
    url: str | None = None,
    label: str = DEFAULT_LINK_LABEL,
    when: datetime | None = None,
) -> ContextBlock | None:
    """A footer joining an optional note, deeplink and timestamp.

    The deeplink is a mrkdwn link rather than an ``actions`` button on purpose:
    any Block Kit button -- even a ``url``-only one -- dispatches an interaction
    to the app, and with no request URL configured Slack warns the viewer.
    """
    parts: list[str] = []
    if note:
        parts.append(str(fit(note, limits.CONTEXT_TEXT_MAX)))
    if url:
        parts.append(str(link(url, label, budget=limits.CONTEXT_TEXT_MAX)))
    if when is not None:
        parts.append(str(date_token(when)))
    if not parts:
        return None
    return {"type": "context", "elements": [mrkdwn(markup("  •  ".join(parts)))]}


def raw_block(payload: Mapping[str, object]) -> Block:
    """Unchecked escape hatch for block types this module does not model.

    The result counts toward the fifty-block budget but is *not* checked for text
    limits. Prefer the typed builders; run :func:`validate` if you use this.
    """
    return cast("Block", dict(payload))


# ----------------------------------------------------------------- composing


def normalize_fields(fields: FieldsInput | None) -> list[Field]:
    """Accept either a plain mapping or a sequence of :class:`Field`."""
    if fields is None:
        return []
    if isinstance(fields, Mapping):
        return [Field(label=k, value=v) for k, v in fields.items()]
    return list(fields)


def fallback_text(
    text: str,
    *,
    severity: Severity = Severity.INFO,
    title: str | None = None,
    fields: Sequence[Field] = (),
) -> str:
    """Derive the ``text`` field -- what a lock screen and a screen reader get.

    Built from raw values with no mrkdwn and no angle-links, since ``*`` and
    ``<url|label>`` leak into a push preview as literal noise. project-x omits
    this field entirely, so its alerts have no usable push preview at all.
    """
    subject = title if title else text
    detail = text if title else ""
    if not detail and fields:
        detail = "; ".join(f"{f.label}: {f.value}" for f in fields[:3])
    if not subject:
        subject, detail = detail, ""
    head = f"{severity.emoji} {severity.word}: {collapse(subject)}"
    if detail:
        head = f"{head} — {collapse(detail)}"
    # Escaped like any other text Slack parses, but free of mrkdwn and links.
    return str(fit(head, limits.FALLBACK_TEXT_MAX))


def build_message(
    text: str,
    *,
    severity: Severity = Severity.INFO,
    title: str | None = None,
    fields: FieldsInput | None = None,
    link_url: str | None = None,
    link_label: str = DEFAULT_LINK_LABEL,
    icon: str | None = None,
    footer: str | None = None,
    timestamp: datetime | None = None,
) -> MessagePayload:
    """Compose a full message: header, body, fields, footer.

    Never raises and never produces a payload Slack would reject -- over-long
    text is truncated, excess fields are chunked, and an unusable URL degrades to
    plain text.
    """
    glyph = icon if icon else severity.emoji
    entries = normalize_fields(fields)

    footer_block = context_footer(
        note=footer, url=link_url, label=link_label, when=timestamp
    )

    # Reserve the fixed blocks first, so the footer can never be what gets
    # dropped when a caller passes an unreasonable number of fields.
    reserved = (1 if title else 0) + (1 if text else 0) + (1 if footer_block else 0)
    capacity = (limits.BLOCKS_MAX - reserved) * limits.FIELDS_PER_SECTION
    if len(entries) > capacity:
        omitted = len(entries) - (capacity - 1)
        entries = [
            *entries[: capacity - 1],
            Field(label="…", value=f"{omitted} more fields omitted"),
        ]

    blocks: list[Block] = []
    if title:
        blocks.append(header(title, icon=glyph))
    if text:
        blocks.append(section_text(text, prefix="" if title else f"{glyph} "))
    blocks.extend(section_fields(entries))
    if footer_block is not None:
        blocks.append(footer_block)

    return {
        "text": fallback_text(text, severity=severity, title=title, fields=entries),
        "blocks": blocks,
    }


# ---------------------------------------------------------------- validation


def validate(payload: MessagePayload) -> None:
    """Raise :class:`PayloadTooLarge` if anything exceeds a hard Slack limit.

    :func:`build_message` is designed never to trip this. It ships so that every
    test can assert it, which is what makes "cannot produce ``invalid_blocks``" a
    checked claim rather than an aspiration, and so callers using
    :func:`raw_block` have a way to check their work.
    """
    blocks = payload["blocks"]
    if len(blocks) > limits.BLOCKS_MAX:
        raise PayloadTooLarge(f"{len(blocks)} blocks exceeds {limits.BLOCKS_MAX}")
    for index, block in enumerate(blocks):
        _validate_block(index, block)


def _validate_block(index: int, block: Block) -> None:
    # Narrowing must test block["type"] directly -- binding the tag to a local
    # first defeats mypy's tagged-union narrowing over these TypedDicts.
    if block["type"] == "header":
        _check(index, "header.text", block["text"]["text"], limits.HEADER_TEXT_MAX)
    elif block["type"] == "section":
        if "text" not in block and "fields" not in block:
            raise PayloadTooLarge(f"block {index}: section needs text or fields")
        if "text" in block:
            _check(
                index, "section.text", block["text"]["text"], limits.SECTION_TEXT_MAX
            )
        if "fields" in block:
            entries = block["fields"]
            if not entries:
                raise PayloadTooLarge(
                    f"block {index}: section.fields must not be empty"
                )
            if len(entries) > limits.FIELDS_PER_SECTION:
                raise PayloadTooLarge(
                    f"block {index}: {len(entries)} fields exceeds "
                    f"{limits.FIELDS_PER_SECTION}"
                )
            for entry in entries:
                _check(index, "section.fields", entry["text"], limits.FIELD_TEXT_MAX)
    elif (
        block["type"] == "context"
        and len(block["elements"]) > limits.CONTEXT_ELEMENTS_MAX
    ):
        raise PayloadTooLarge(
            f"block {index}: context.elements exceeds {limits.CONTEXT_ELEMENTS_MAX}"
        )


def _check(index: int, slot: str, value: str, limit: int) -> None:
    if len(value) > limit:
        raise PayloadTooLarge(
            f"block {index}: {slot} is {len(value)} characters, limit is {limit}"
        )


__all__ = [
    "DEFAULT_LINK_LABEL",
    "Block",
    "ContextBlock",
    "DividerBlock",
    "HeaderBlock",
    "MessagePayload",
    "MrkdwnText",
    "PlainText",
    "SectionBlock",
    "build_message",
    "context_footer",
    "escape",
    "fallback_text",
    "field_object",
    "header",
    "mrkdwn",
    "normalize_fields",
    "plain",
    "raw_block",
    "section_fields",
    "section_text",
    "validate",
]
