"""
Text normalization utilities applied to raw extracted text before NLP processing.
"""

from __future__ import annotations

import re
import unicodedata

# Ligature → ASCII replacement table
_LIGATURES: dict[str, str] = {
    "\uFB00": "ff",
    "\uFB01": "fi",
    "\uFB02": "fl",
    "\uFB03": "ffi",
    "\uFB04": "ffl",
    "\uFB05": "st",
    "\uFB06": "st",
}
_LIGATURE_TABLE = str.maketrans(_LIGATURES)

# Control characters (everything below 0x20 except tab and newlines)
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")

# Collapse runs of spaces/tabs (but NOT newlines — preserved for paragraph detection)
_HORIZONTAL_SPACE_RE = re.compile(r"[ \t]+")

# Normalize line endings and collapse 3+ consecutive blank lines to 2
_LINE_ENDING_RE = re.compile(r"\r\n|\r")
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")


def normalize_unicode(text: str) -> str:
    """Apply NFC Unicode normalization."""
    return unicodedata.normalize("NFC", text)


def fix_ligatures(text: str) -> str:
    """Replace typographic ligatures with their ASCII equivalents."""
    return text.translate(_LIGATURE_TABLE)


def remove_control_chars(text: str) -> str:
    """Strip non-printable control characters (preserve tabs and newlines)."""
    return _CONTROL_CHAR_RE.sub("", text)


def clean_whitespace(text: str) -> str:
    """Normalize line endings and collapse excess horizontal whitespace."""
    text = _LINE_ENDING_RE.sub("\n", text)
    text = _HORIZONTAL_SPACE_RE.sub(" ", text)
    text = _EXCESS_BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()


def normalize_text(text: str) -> str:
    """Apply all normalizations in the correct order."""
    text = normalize_unicode(text)
    text = fix_ligatures(text)
    text = remove_control_chars(text)
    text = clean_whitespace(text)
    return text
