"""Text helpers. Their exact behaviour is part of the expected results in shared/golden.json."""

from __future__ import annotations

import re

# Languages disagree about a few whitespace characters. Naming them keeps the rules portable.
SPACE = r"[\s\u0085\ufeff\x1c-\x1f]+"
_SPACE_RE = re.compile(SPACE)
SENTENCE_END = (".", "!", "?", "\u2026", "\u0964")


def collapse(text: str) -> str:
    return _SPACE_RE.sub(" ", text).strip(" ")


def shorten(text: str, limit: int) -> str:
    """Collapse whitespace and cut at a word, so that the result has at most `limit` characters."""
    clean = collapse(text)
    if len(clean) <= limit:
        return clean
    head = clean[: limit - 1]
    space = head.rfind(" ")
    if space > limit // 2:
        head = head[:space]
    return head.rstrip(" ") + "\u2026"


def as_sentence(text: str) -> str:
    clean = collapse(text)
    return clean if not clean or clean.endswith(SENTENCE_END) else clean + "."
