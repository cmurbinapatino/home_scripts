"""Tests for src/ingestion/normalizers.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.ingestion.normalizers import (
    clean_whitespace,
    fix_ligatures,
    normalize_text,
    normalize_unicode,
    remove_control_chars,
)


def test_normalize_unicode():
    # NFC: composed form
    text = "caf\u0065\u0301"  # e + combining acute = é
    result = normalize_unicode(text)
    assert result == "caf\u00e9"


def test_fix_ligatures():
    assert fix_ligatures("\uFB01le") == "file"
    assert fix_ligatures("\uFB00ort") == "ffort"


def test_remove_control_chars():
    text = "hola\x00mundo\x01fin"
    result = remove_control_chars(text)
    assert "\x00" not in result
    assert "hola" in result and "mundo" in result


def test_clean_whitespace_collapses_spaces():
    text = "hola   mundo"
    assert clean_whitespace(text) == "hola mundo"


def test_clean_whitespace_preserves_paragraphs():
    text = "párrafo 1\n\npárrafo 2"
    result = clean_whitespace(text)
    assert "\n\n" in result


def test_clean_whitespace_collapses_excess_blank_lines():
    text = "a\n\n\n\nb"
    result = clean_whitespace(text)
    assert result.count("\n") == 2  # only two newlines remain


def test_normalize_text_pipeline():
    text = "\x00hola\uFB01n  mundo\n\n\n\nfin"
    result = normalize_text(text)
    assert "\x00" not in result
    assert "fin" in result
    assert "  " not in result
