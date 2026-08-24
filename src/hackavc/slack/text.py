"""Escaping, truncation and link/date formatting for Slack text.

The escaping rule is enforced by the type system rather than by discipline:
:data:`Escaped` is a ``NewType`` whose only public producers are :func:`escape`
and :func:`fit`, and the primitive block builders in
:mod:`hackavc.slack.blocks` accept nothing else. Passing a raw ``str`` where an
``Escaped`` is wanted is a mypy error, so an unescaped value cannot reach Slack
by accident.

Slack wants exactly three characters escaped -- ``&``, ``<`` and ``>``. Its docs
are explicit that you must *not* URL-encode the whole string.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final, NewType
from urllib.parse import urlsplit

#: Text that is safe to place inside a Slack text object.
Escaped = NewType("Escaped", str)

ELLIPSIS: Final = "…"  # single character, so budgets stay simple

_ESCAPES: Final = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;"})

_SAFE_SCHEMES: Final = frozenset({"http", "https", "mailto"})

#: Slack's cap on a button URL; also a sane ceiling for a link in text.
_URL_MAX: Final = 3000


def escape(raw: str) -> Escaped:
    """Escape the three characters Slack reserves.

    >>> escape("Q3 & Q4 <review>")
    'Q3 &amp; Q4 &lt;review&gt;'
    """
    return Escaped(raw.translate(_ESCAPES))


def markup(literal: str) -> Escaped:
    """Assert that a literal *we* authored is already Slack-safe.

    For scaffolding such as ``*``, ``\\n`` and ``<url|label>`` wrappers. Never
    call this with caller-supplied text.
    """
    return Escaped(literal)


def fit(raw: str, limit: int) -> Escaped:
    """Escape ``raw``, shortened so the *escaped* form fits within ``limit``.

    Escaping expands text -- a string of 150 ``&`` becomes 750 characters -- so
    truncating first and escaping afterwards can still overflow, and escaping
    first and slicing afterwards can cut an entity such as ``&amp;`` in half.
    This walks the raw string instead, keeping the largest prefix whose escaped
    length fits, and appends a one-character ellipsis.

    >>> fit("hello world", 8)
    'hello w…'
    """
    if limit <= 0:
        return Escaped("")
    out = escape(raw)
    if len(out) <= limit:
        return out
    lo, hi = 0, len(raw)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(escape(raw[:mid])) + 1 <= limit:
            lo = mid
        else:
            hi = mid - 1
    return Escaped(escape(raw[:lo]) + ELLIPSIS)


def collapse(raw: str) -> str:
    """Flatten all whitespace runs to single spaces.

    ``plain_text`` slots such as a header render newlines poorly.
    """
    return " ".join(raw.split())


def sanitize_url(url: str) -> str | None:
    """Return a URL safe to embed in ``<url|label>``, or ``None`` if unusable.

    Rejects anything outside an http/https/mailto allowlist, so a caller cannot
    turn a data-driven field into a ``javascript:`` link. Never truncates -- a
    shortened URL is a broken URL, so an over-long one is dropped instead.
    """
    candidate = url.strip()
    if len(candidate) > _URL_MAX:
        return None
    parts = urlsplit(candidate)
    scheme = parts.scheme.lower()
    if scheme not in _SAFE_SCHEMES:
        return None
    if scheme != "mailto" and not parts.netloc:
        return None
    return (
        candidate.replace("&", "&amp;")
        .replace("<", "%3C")
        .replace(">", "%3E")
        .replace("|", "%7C")
    )


def link(url: str | None, label: str, *, budget: int) -> Escaped:
    """Render ``<url|label>``, degrading to the bare label when unusable.

    Degrading rather than raising is deliberate: a formatter that throws turns a
    monitoring alert into a second incident.
    """
    safe = sanitize_url(url) if url else None
    if safe is None:
        return fit(label, budget)
    overhead = len(safe) + 3  # '<' + '|' + '>'
    if overhead >= budget:
        return fit(label, budget)
    return Escaped(f"<{safe}|{fit(label, budget - overhead)}>")


def date_token(when: datetime, fmt: str = "{date_short_pretty} {time}") -> Escaped:
    """Render Slack's ``<!date^...>`` token, localised to each viewer's timezone.

    Naive datetimes are rejected rather than coerced: ``.timestamp()`` on a naive
    datetime silently applies the *server's* zone, which is a wrong-by-hours bug
    that never shows up in CI.
    """
    if when.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    unix = int(when.timestamp())
    zone = when.tzname() or "UTC"
    # Built explicitly rather than with %-d / %#d, which are platform-specific.
    fallback = f"{when:%b} {when.day}, {when.year} at {when:%H:%M} {zone}"
    return Escaped(f"<!date^{unix}^{fmt}|{fallback}>")
