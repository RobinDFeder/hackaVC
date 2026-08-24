from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone

import pytest

from hackavc.slack.text import (
    collapse,
    date_token,
    escape,
    fit,
    link,
    sanitize_url,
)


def test_escape_covers_exactly_the_three_reserved_characters() -> None:
    assert escape("a & b < c > d") == "a &amp; b &lt; c &gt; d"


@pytest.mark.parametrize("raw", ["plain", "100% done", "a/b?c=d", "quote \" and '"])
def test_escape_leaves_everything_else_alone(raw: str) -> None:
    assert escape(raw) == raw


def test_fit_returns_input_when_it_already_fits() -> None:
    assert fit("hello", 10) == "hello"


def test_fit_truncates_with_a_single_character_ellipsis() -> None:
    out = fit("hello world", 8)
    assert out == "hello w…"
    assert len(out) == 8


def test_fit_measures_the_escaped_length_not_the_raw_length() -> None:
    # 400 ampersands escape to 2000 characters; a naive truncate-then-escape
    # would overflow, and a naive escape-then-slice would cut "&amp;" in half.
    out = fit("&" * 400, 100)
    assert len(out) <= 100
    assert re.search(r"&(?!amp;|lt;|gt;)", out) is None


def test_fit_handles_a_limit_of_one() -> None:
    assert fit("anything", 1) == "…"


@pytest.mark.parametrize("limit", [0, -1])
def test_fit_returns_empty_for_a_nonpositive_limit(limit: int) -> None:
    assert fit("anything", limit) == ""


def test_collapse_flattens_all_whitespace() -> None:
    assert collapse("A\nB\tC   D") == "A B C D"


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:text/html,<script>",
        "file:///etc/passwd",
        "ftp://example.com",
        "not a url",
        "https://",
    ],
)
def test_sanitize_url_rejects_anything_outside_the_allowlist(url: str) -> None:
    assert sanitize_url(url) is None


def test_sanitize_url_rejects_an_over_long_url() -> None:
    assert sanitize_url("https://example.com/" + "a" * 3000) is None


def test_sanitize_url_encodes_the_characters_that_would_break_a_link() -> None:
    assert sanitize_url("https://x.test/a?b=1&c=2<>|") == (
        "https://x.test/a?b=1&amp;c=2%3C%3E%7C"
    )


def test_link_renders_an_angle_link() -> None:
    assert link("https://x.test/d/1", "Acme", budget=200) == "<https://x.test/d/1|Acme>"


def test_link_escapes_a_label_that_could_terminate_the_link() -> None:
    out = link("https://x.test", "a > b", budget=200)
    assert out == "<https://x.test|a &gt; b>"


def test_link_degrades_to_plain_text_for_an_unusable_url() -> None:
    assert link("javascript:alert(1)", "Acme", budget=200) == "Acme"


def test_link_degrades_when_the_url_would_consume_the_whole_budget() -> None:
    assert link("https://x.test/" + "a" * 200, "Acme", budget=50) == "Acme"


def test_date_token_renders_slacks_localising_form() -> None:
    when = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    assert date_token(when) == (
        "<!date^1781524800^{date_short_pretty} {time}|Jun 15, 2026 at 12:00 UTC>"
    )


def test_date_token_rejects_a_naive_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        date_token(datetime(2026, 6, 15, 12, 0))


def test_date_token_uses_the_same_instant_regardless_of_zone() -> None:
    utc = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    elsewhere = utc.astimezone(timezone(timedelta(hours=5)))
    assert "1781524800" in date_token(elsewhere)
