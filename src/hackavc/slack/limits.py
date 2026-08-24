"""Slack Block Kit limits, in one place.

Every value here was confirmed against Slack's published Block Kit reference.
No other module in this package may hardcode a numeric limit.
"""

from __future__ import annotations

from typing import Final

#: ``header.text`` is a plain_text object.
HEADER_TEXT_MAX: Final = 150

#: ``section.text`` mrkdwn object.
SECTION_TEXT_MAX: Final = 3000

#: Each entry of ``section.fields``.
FIELD_TEXT_MAX: Final = 2000

#: Slack renders at most 10 fields per section block.
FIELDS_PER_SECTION: Final = 10

#: Blocks per message (100 for views/modals, which we do not emit).
BLOCKS_MAX: Final = 50

#: ``context.elements``.
CONTEXT_ELEMENTS_MAX: Final = 10

#: A conservative cap on our single joined context element.
CONTEXT_TEXT_MAX: Final = 200

#: The top-level ``text`` fallback. Slack allows far more; a lock screen shows
#: only the first line or so, and a long fallback is pure noise.
FALLBACK_TEXT_MAX: Final = 200

#: Labels are meant to be short; the rest of the field budget goes to the value.
FIELD_LABEL_MAX: Final = 200
