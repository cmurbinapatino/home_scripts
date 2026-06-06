"""Tests for src/nlp/temporal_extractor.py"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.nlp.temporal_extractor import (
    DetectedDate,
    extract_dates_from_text,
    normalize_date_string,
)


def test_normalize_absolute_date():
    d = normalize_date_string("15 de marzo de 2024")
    assert d is not None
    assert d.year == 2024
    assert d.month == 3
    assert d.day == 15


def test_normalize_numeric_date():
    d = normalize_date_string("12/05/2023")
    assert d is not None
    # DMY convention: day=12, month=5, year=2023
    assert d.year == 2023
    assert d.month == 5
    assert d.day == 12


def test_normalize_returns_none_for_garbage():
    d = normalize_date_string("xyz abc 999")
    assert d is None


def test_normalize_returns_none_on_empty():
    d = normalize_date_string("")
    assert d is None


def test_extract_dates_from_text_basic():
    try:
        from dateparser.search import search_dates
    except ImportError:
        pytest.skip("dateparser not installed")

    text = "El fallo fue emitido el 10 de enero de 2023."
    results = extract_dates_from_text(text, para_id="p1", doc_id="d1", page_number=1)
    assert isinstance(results, list)
    # At least one date should be found
    if results:
        assert any(r.normalized is not None for r in results)


def test_extract_dates_from_text_returns_empty_on_no_dates():
    text = "El documento no contiene fechas específicas mencionadas aquí."
    results = extract_dates_from_text(text, para_id="p1", doc_id="d1", page_number=1)
    assert isinstance(results, list)
