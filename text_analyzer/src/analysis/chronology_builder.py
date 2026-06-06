"""
Build a chronological timeline of detected dates across documents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from src.core.logging_utils import get_logger
from src.nlp.temporal_extractor import DetectedDate

logger = get_logger(__name__)


@dataclass
class ChronologyEntry:
    doc_id: str
    para_id: str
    page_number: int
    raw_date: str
    normalized_date: date | None
    paragraph_text: str


def build_chronology(
    detected_dates: list[DetectedDate],
    paragraphs_by_id: dict[str, object],   # dict[str, Paragraph]
) -> list[ChronologyEntry]:
    """
    Join detected dates with their parent paragraphs.
    Sort by normalized_date ascending; entries with no parseable date go to the end.
    """
    entries: list[ChronologyEntry] = []

    for det in detected_dates:
        para = paragraphs_by_id.get(det.para_id)
        para_text = para.text if para else ""

        entries.append(
            ChronologyEntry(
                doc_id=det.doc_id,
                para_id=det.para_id,
                page_number=det.page_number,
                raw_date=det.raw_text,
                normalized_date=det.normalized,
                paragraph_text=para_text,
            )
        )

    # Sort: dated entries first, then undated
    entries.sort(
        key=lambda e: (e.normalized_date is None, e.normalized_date or date.min)
    )
    return entries


def chronology_to_dataframe(entries: list[ChronologyEntry]) -> pd.DataFrame:
    """Convert a list of ChronologyEntry objects to a sorted DataFrame."""
    rows = [
        {
            "doc_id": e.doc_id,
            "para_id": e.para_id,
            "pagina": e.page_number,
            "fecha_raw": e.raw_date,
            "fecha_normalizada": e.normalized_date.isoformat() if e.normalized_date else "",
            "parrafo_texto": e.paragraph_text,
        }
        for e in entries
    ]
    return pd.DataFrame(rows)
