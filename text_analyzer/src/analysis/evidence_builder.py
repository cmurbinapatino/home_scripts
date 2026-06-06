"""
Assembles the master evidence DataFrame from all pipeline outputs.

One row per (MatchResult × DetectedDate) combination.
When a paragraph has no detected dates, it still appears as a row with empty date fields.
"""

from __future__ import annotations

import pandas as pd

from src.analysis.comparison_engine import ComparisonResult
from src.analysis.paragraph_extractor import Paragraph
from src.core.logging_utils import get_logger
from src.nlp.keyword_matcher import MatchResult
from src.nlp.temporal_extractor import DetectedDate

logger = get_logger(__name__)

EVIDENCE_COLUMNS = [
    "expediente_id",
    "documento",
    "tipo_documento",
    "fecha_documento",
    "pagina",
    "parrafo_id",
    "tema",
    "termino_detectado",
    "parrafo_completo",
    "fecha_detectada",
    "fecha_normalizada",
    "score_similitud",
    "score_nli",
    "clasificacion_comparacion",
    "actor_mencionado",
    "observaciones",
]


def build_evidence_row(
    match: MatchResult,
    paragraph: Paragraph,
    detected_date: DetectedDate | None,
    comparison: ComparisonResult | None,
    expediente_id: str,
    tipo_documento: str = "",
    fecha_documento: str = "",
    observaciones: str = "",
) -> dict:
    """Build a single evidence row dict matching EVIDENCE_COLUMNS."""
    return {
        "expediente_id": expediente_id,
        "documento": match.doc_id,
        "tipo_documento": tipo_documento,
        "fecha_documento": fecha_documento,
        "pagina": paragraph.page_number,
        "parrafo_id": match.para_id,
        "tema": match.theme,
        "termino_detectado": match.term_detected,
        "parrafo_completo": match.paragraph_text,
        "fecha_detectada": detected_date.raw_text if detected_date else "",
        "fecha_normalizada": (
            detected_date.normalized.isoformat() if detected_date and detected_date.normalized else ""
        ),
        "score_similitud": comparison.similarity_score if comparison else None,
        "score_nli": comparison.nli_score if comparison else None,
        "clasificacion_comparacion": comparison.classification if comparison else "",
        "actor_mencionado": match.actor_mentioned,
        "observaciones": observaciones,
    }


def build_evidence_dataframe(
    match_results: list[MatchResult],
    paragraphs_by_id: dict[str, Paragraph],
    dates_by_para: dict[str, list[DetectedDate]],
    comparisons_by_para: dict[str, ComparisonResult],
    expediente_id: str,
    tipo_documento_map: dict[str, str] | None = None,
    fecha_documento_map: dict[str, str] | None = None,
) -> pd.DataFrame:
    """
    Join all pipeline outputs on para_id.

    For each match:
      - If the paragraph has detected dates, produce one row per date.
      - If no dates, produce one row with empty date fields.
    """
    tipo_documento_map = tipo_documento_map or {}
    fecha_documento_map = fecha_documento_map or {}
    rows: list[dict] = []

    for match in match_results:
        para = paragraphs_by_id.get(match.para_id)
        if para is None:
            # Para not found — use data from match itself
            para = Paragraph(
                para_id=match.para_id,
                doc_id=match.doc_id,
                page_number=match.page_number,
                para_index=-1,
                text=match.paragraph_text,
            )

        comparison = comparisons_by_para.get(match.para_id)
        dates = dates_by_para.get(match.para_id, [])
        tipo = tipo_documento_map.get(match.doc_id, "")
        fecha_doc = fecha_documento_map.get(match.doc_id, "")

        if dates:
            for det_date in dates:
                rows.append(
                    build_evidence_row(
                        match=match,
                        paragraph=para,
                        detected_date=det_date,
                        comparison=comparison,
                        expediente_id=expediente_id,
                        tipo_documento=tipo,
                        fecha_documento=fecha_doc,
                    )
                )
        else:
            rows.append(
                build_evidence_row(
                    match=match,
                    paragraph=para,
                    detected_date=None,
                    comparison=comparison,
                    expediente_id=expediente_id,
                    tipo_documento=tipo,
                    fecha_documento=fecha_doc,
                )
            )

    if not rows:
        return pd.DataFrame(columns=EVIDENCE_COLUMNS)

    df = pd.DataFrame(rows, columns=EVIDENCE_COLUMNS)
    logger.info("Evidence DataFrame: %d row(s) built for expediente %s", len(df), expediente_id)
    return df


def merge_evidence_dataframes(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate multiple expediente DataFrames and reset the index."""
    if not dfs:
        return pd.DataFrame(columns=EVIDENCE_COLUMNS)
    return pd.concat(dfs, ignore_index=True)
