"""
Date detection and normalization from paragraph text.

Combines spaCy NER (DATE entities) with dateparser for robust Spanish-language
date extraction. Handles absolute and relative dates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.core.logging_utils import get_logger

logger = get_logger(__name__)

_DATEPARSER_SETTINGS = {
    "PREFER_DAY_OF_MONTH": "first",
    "DATE_ORDER": "DMY",               # Spanish date convention
    "LANGUAGES": ["es"],
    "RETURN_TIME_AS_PERIOD": False,
    "PREFER_LOCALE_DATE_ORDER": False,
}


@dataclass
class DetectedDate:
    raw_text: str
    normalized: date | None
    source: str          # "spacy_ner" | "dateparser" | "both"
    para_id: str
    doc_id: str
    page_number: int


def normalize_date_string(raw: str, language: str = "es") -> date | None:
    """
    Attempt to parse an arbitrary date string using dateparser.
    Returns None (never raises) if the string cannot be parsed.
    """
    try:
        import dateparser
    except ImportError:
        logger.warning("dateparser not installed")
        return None

    settings = dict(_DATEPARSER_SETTINGS)
    settings["LANGUAGES"] = [language]
    try:
        parsed = dateparser.parse(raw, settings=settings)
        return parsed.date() if parsed else None
    except Exception:
        return None


def _deduplicate_spans(
    spans: list[tuple[int, int, str]]
) -> list[tuple[int, int, str]]:
    """Remove overlapping spans, keeping the longer one."""
    spans_sorted = sorted(spans, key=lambda s: (s[0], -(s[1] - s[0])))
    result: list[tuple[int, int, str]] = []
    last_end = -1
    for start, end, text in spans_sorted:
        if start >= last_end:
            result.append((start, end, text))
            last_end = end
    return result


def extract_dates_from_paragraph(
    doc,                 # spacy.tokens.Doc
    para_id: str,
    doc_id: str,
    page_number: int,
    language: str = "es",
) -> list[DetectedDate]:
    """
    Extract dates from a spaCy Doc object.

    Strategy:
    1. Collect DATE entities from spaCy NER.
    2. Run dateparser on each entity text.
    3. Run dateparser on the full paragraph text to catch dates missed by NER.
    4. Deduplicate overlapping span positions.
    """
    spans: list[tuple[int, int, str]] = []

    # 1. spaCy NER DATE entities
    ner_texts: set[str] = set()
    for ent in doc.ents:
        if ent.label_ == "DATE":
            spans.append((ent.start_char, ent.end_char, ent.text))
            ner_texts.add(ent.text)

    deduped = _deduplicate_spans(spans)
    results: list[DetectedDate] = []
    seen_raws: set[str] = set()

    for _start, _end, raw_text in deduped:
        if raw_text in seen_raws:
            continue
        seen_raws.add(raw_text)
        norm = normalize_date_string(raw_text, language)
        results.append(
            DetectedDate(
                raw_text=raw_text,
                normalized=norm,
                source="spacy_ner",
                para_id=para_id,
                doc_id=doc_id,
                page_number=page_number,
            )
        )

    return results


def extract_dates_from_text(
    text: str,
    para_id: str,
    doc_id: str,
    page_number: int,
    language: str = "es",
) -> list[DetectedDate]:
    """
    Extract dates from raw text using dateparser's search utility.
    Used when spaCy NER is not available or as a supplementary pass.
    """
    try:
        from dateparser.search import search_dates
    except ImportError:
        logger.warning("dateparser.search not available")
        return []

    try:
        found = search_dates(text, languages=[language], settings=_DATEPARSER_SETTINGS) or []
    except Exception as exc:
        logger.debug("dateparser.search_dates failed: %s", exc)
        return []

    results: list[DetectedDate] = []
    seen: set[str] = set()
    for raw_text, parsed_dt in found:
        if raw_text in seen:
            continue
        seen.add(raw_text)
        norm = parsed_dt.date() if parsed_dt else None
        results.append(
            DetectedDate(
                raw_text=raw_text,
                normalized=norm,
                source="dateparser",
                para_id=para_id,
                doc_id=doc_id,
                page_number=page_number,
            )
        )
    return results
