from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from hackavc.slack import limits
from hackavc.slack.blocks import (
    MessagePayload,
    build_message,
    context_footer,
    fallback_text,
    field_object,
    header,
    normalize_fields,
    raw_block,
    section_fields,
    section_text,
    validate,
)
from hackavc.slack.errors import PayloadTooLarge
from hackavc.slack.models import Field, Severity

GOLDEN = Path(__file__).parent / "data"
WHEN = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


def assert_valid(payload: MessagePayload) -> None:
    """Every payload this suite builds must survive the shipped validator."""
    validate(payload)


# ------------------------------------------------------------- primitives


def test_header_prefixes_the_glyph_and_forces_plain_text() -> None:
    assert header("Deal at risk", icon="🔴") == {
        "type": "header",
        "text": {"type": "plain_text", "text": "🔴 Deal at risk", "emoji": True},
    }


def test_header_escapes_and_flattens() -> None:
    block = header("Q3 & Q4\n<review>", icon="🔵")
    assert block["text"]["text"] == "🔵 Q3 &amp; Q4 &lt;review&gt;"


def test_section_text_is_mrkdwn() -> None:
    assert section_text("hello") == {
        "type": "section",
        "text": {"type": "mrkdwn", "text": "hello"},
    }


def test_field_object_uses_the_label_newline_value_convention() -> None:
    assert field_object(Field("Customer", "Acme <&> Co")) == {
        "type": "mrkdwn",
        "text": "*Customer*\nAcme &lt;&amp;&gt; Co",
    }


def test_field_object_links_the_value_when_given_a_url() -> None:
    got = field_object(Field("Customer", "Acme", "https://x.test/c/42?a=1&b=2"))
    assert got["text"] == "*Customer*\n<https://x.test/c/42?a=1&amp;b=2|Acme>"


def test_context_footer_joins_note_link_and_timestamp() -> None:
    block = context_footer(note="env: local", url="https://x.test", when=WHEN)
    assert block is not None
    assert block["elements"][0]["text"] == (
        "env: local  •  <https://x.test|Open dashboard>  •  "
        "<!date^1781524800^{date_short_pretty} {time}|Jun 15, 2026 at 12:00 UTC>"
    )


def test_context_footer_is_omitted_when_there_is_nothing_to_say() -> None:
    assert context_footer() is None


def test_normalize_fields_accepts_a_plain_mapping() -> None:
    assert normalize_fields({"Run": "42"}) == [Field("Run", "42")]


def test_normalize_fields_preserves_a_sequence() -> None:
    fields = [Field("a", "1"), Field("b", "2")]
    assert normalize_fields(fields) == fields


# ---------------------------------------------------------------- golden


def test_golden_full_message() -> None:
    payload = build_message(
        "Churn risk rose overnight.",
        severity=Severity.CRITICAL,
        title="Deal at risk",
        fields={"Company": "Acme <&> Co", "Score": "32"},
        link_url="http://localhost:3000/deals/d1",
        footer="risk model v2",
        timestamp=WHEN,
    )
    assert payload == json.loads((GOLDEN / "full.json").read_text())
    assert_valid(payload)


def test_golden_minimal_message() -> None:
    payload = build_message("just a note")
    assert payload == json.loads((GOLDEN / "minimal.json").read_text())
    assert_valid(payload)


def test_golden_linked_fields_message() -> None:
    payload = build_message(
        "Two companies matched.",
        severity=Severity.SUCCESS,
        title="Screen complete",
        fields=[
            Field("Acme", "score 91", "http://localhost:3000/deals/a"),
            Field("Globex", "score 88", "http://localhost:3000/deals/b"),
        ],
    )
    assert payload == json.loads((GOLDEN / "linked.json").read_text())
    assert_valid(payload)


# ----------------------------------------------------------- composition


def test_message_without_a_title_prefixes_the_glyph_to_the_body() -> None:
    payload = build_message("just a note", severity=Severity.WARNING)
    assert len(payload["blocks"]) == 1
    block = payload["blocks"][0]
    assert block["type"] == "section"
    assert "text" in block
    assert block["text"]["text"] == "🟡 just a note"


def test_icon_overrides_the_severity_glyph() -> None:
    payload = build_message("x", title="Signal", severity=Severity.INFO, icon="📡")
    block = payload["blocks"][0]
    assert block["type"] == "header"
    assert block["text"]["text"] == "📡 Signal"


def test_empty_fields_emit_no_section_at_all() -> None:
    # Slack rejects a section carrying an empty "fields" array.
    payload = build_message("body", title="Title", fields={})
    assert all("fields" not in block for block in payload["blocks"])
    assert_valid(payload)


def test_fifteen_fields_chunk_ten_then_five_preserving_order() -> None:
    fields = {f"k{i}": str(i) for i in range(15)}
    payload = build_message("body", title="Title", fields=fields)
    sections = [
        block
        for block in payload["blocks"]
        if block["type"] == "section" and "fields" in block
    ]
    assert [len(section["fields"]) for section in sections] == [10, 5]
    flat = [entry["text"] for section in sections for entry in section["fields"]]
    assert flat[0] == "*k0*\n0"
    assert flat[-1] == "*k14*\n14"
    assert_valid(payload)


def test_link_url_none_omits_the_context_block() -> None:
    payload = build_message("body", title="Title", fields={"Deal": "d1"})
    assert all(block["type"] != "context" for block in payload["blocks"])
    assert_valid(payload)


def test_unsafe_url_degrades_to_plain_text_and_still_validates() -> None:
    payload = build_message("body", title="Title", link_url="javascript:alert(1)")
    context = [block for block in payload["blocks"] if block["type"] == "context"]
    assert len(context) == 1
    assert context[0]["elements"][0]["text"] == "Open dashboard"
    assert_valid(payload)


# ------------------------------------------------------------- limits


def test_a_300_character_title_is_cut_to_the_header_limit() -> None:
    payload = build_message("body", title="T" * 300, severity=Severity.INFO)
    block = payload["blocks"][0]
    assert block["type"] == "header"
    text = block["text"]["text"]
    assert len(text) == limits.HEADER_TEXT_MAX
    assert text.startswith("🔵 ")
    assert text.endswith("…")
    assert_valid(payload)


def test_the_fallback_truncates_independently_of_the_header() -> None:
    payload = build_message("body", title="T" * 300)
    assert len(payload["text"]) <= limits.FALLBACK_TEXT_MAX


def test_a_long_body_is_cut_to_the_section_limit() -> None:
    payload = build_message("B" * 5000, title="Title")
    block = payload["blocks"][1]
    assert block["type"] == "section"
    assert "text" in block
    assert len(block["text"]["text"]) <= limits.SECTION_TEXT_MAX
    assert_valid(payload)


def test_five_hundred_fields_stay_within_the_block_budget() -> None:
    payload = build_message(
        "body",
        title="Title",
        fields={f"k{i}": str(i) for i in range(500)},
        link_url="https://x.test",
        footer="note",
    )
    assert len(payload["blocks"]) <= limits.BLOCKS_MAX
    # The footer must survive; it is reserved before the fields are laid out.
    assert payload["blocks"][-1]["type"] == "context"
    last_section = [
        block
        for block in payload["blocks"]
        if block["type"] == "section" and "fields" in block
    ][-1]
    assert "more fields omitted" in last_section["fields"][-1]["text"]
    assert_valid(payload)


def test_a_field_value_of_pure_ampersands_stays_within_budget() -> None:
    payload = build_message("body", title="Title", fields={"Blob": "&" * 4000})
    section = next(
        block
        for block in payload["blocks"]
        if block["type"] == "section" and "fields" in block
    )
    text = section["fields"][0]["text"]
    assert len(text) <= limits.FIELD_TEXT_MAX
    assert re.search(r"&(?!amp;|lt;|gt;)", text) is None
    assert_valid(payload)


# ------------------------------------------------------------- escaping


def test_markup_in_caller_text_never_reaches_the_wire_unescaped() -> None:
    payload = build_message(
        "<script>alert(1)</script>",
        title="<script>&",
        fields={"<script>": "<script>&"},
        footer="<script>",
    )
    dumped = json.dumps(payload)
    assert "<script>" not in dumped
    assert "&lt;script&gt;" in dumped
    assert_valid(payload)


# ------------------------------------------------------------- fallback


def test_fallback_names_the_severity_in_words() -> None:
    assert fallback_text("body", severity=Severity.CRITICAL, title="Boom") == (
        "🔴 Critical: Boom — body"
    )


def test_fallback_summarises_fields_when_there_is_no_body() -> None:
    fields = [Field("Run", "42"), Field("Records", "128")]
    assert fallback_text("", severity=Severity.INFO, fields=fields) == (
        "🔵 Info: Run: 42; Records: 128"
    )


def test_fallback_carries_no_markup_or_links() -> None:
    payload = build_message(
        "body", title="Title", fields={"Deal": "d1"}, link_url="https://x.test"
    )
    assert "*" not in payload["text"]
    assert "<" not in payload["text"]


@pytest.mark.parametrize("severity", list(Severity))
def test_every_severity_renders(severity: Severity) -> None:
    payload = build_message("body", title="Title", severity=severity)
    block = payload["blocks"][0]
    assert block["type"] == "header"
    assert block["text"]["text"].startswith(severity.emoji)
    assert severity.word in payload["text"]
    assert_valid(payload)


def test_severity_maps_are_total() -> None:
    # A member added without an emoji or a word must fail here, not KeyError in
    # production.
    for severity in Severity:
        assert severity.emoji
        assert severity.word


# ------------------------------------------------------------ validation


def test_validate_rejects_a_raw_block_payload_over_the_block_budget() -> None:
    payload: MessagePayload = {
        "text": "x",
        "blocks": [raw_block({"type": "divider"}) for _ in range(60)],
    }
    with pytest.raises(PayloadTooLarge, match="blocks exceeds"):
        validate(payload)


def test_validate_rejects_an_empty_fields_array() -> None:
    bad: Any = {"type": "section", "fields": []}
    with pytest.raises(PayloadTooLarge, match="must not be empty"):
        validate({"text": "x", "blocks": [bad]})


def test_validate_rejects_a_section_with_neither_text_nor_fields() -> None:
    bad: Any = {"type": "section"}
    with pytest.raises(PayloadTooLarge, match="needs text or fields"):
        validate({"text": "x", "blocks": [bad]})


def test_validate_rejects_an_over_long_header() -> None:
    bad: Any = {
        "type": "header",
        "text": {"type": "plain_text", "text": "T" * 200, "emoji": True},
    }
    with pytest.raises(PayloadTooLarge, match=r"header\.text"):
        validate({"text": "x", "blocks": [bad]})


def test_section_fields_chunks_exactly_at_the_limit() -> None:
    fields = [Field(f"k{i}", str(i)) for i in range(limits.FIELDS_PER_SECTION)]
    assert len(section_fields(fields)) == 1
    assert len(section_fields([*fields, Field("extra", "x")])) == 2
