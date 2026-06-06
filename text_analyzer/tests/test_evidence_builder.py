"""Tests for src/analysis/evidence_builder.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from src.analysis.evidence_builder import (
    EVIDENCE_COLUMNS,
    build_evidence_dataframe,
    build_evidence_row,
    merge_evidence_dataframes,
)
from src.analysis.paragraph_extractor import Paragraph
from src.nlp.keyword_matcher import MatchResult


def _make_match(doc_id="doc1", para_id="doc1_p001_par0000", theme="tutela"):
    return MatchResult(
        doc_id=doc_id,
        page_number=1,
        para_id=para_id,
        theme=theme,
        term_detected="acción de tutela",
        match_type="keyword",
        paragraph_text="Se interpuso acción de tutela contra ESPO.",
        actor_mentioned="ESPO",
        priority="alta",
        tags=["constitucional"],
    )


def _make_para(para_id="doc1_p001_par0000"):
    return Paragraph(
        para_id=para_id,
        doc_id="doc1",
        page_number=1,
        para_index=0,
        text="Se interpuso acción de tutela contra ESPO.",
    )


def test_build_evidence_row_has_all_columns():
    row = build_evidence_row(
        match=_make_match(),
        paragraph=_make_para(),
        detected_date=None,
        comparison=None,
        expediente_id="EXP001",
    )
    for col in EVIDENCE_COLUMNS:
        assert col in row, f"Missing column: {col}"


def test_build_evidence_row_paragraph_text():
    row = build_evidence_row(
        match=_make_match(),
        paragraph=_make_para(),
        detected_date=None,
        comparison=None,
        expediente_id="EXP001",
    )
    assert row["parrafo_completo"] == "Se interpuso acción de tutela contra ESPO."


def test_build_evidence_dataframe_columns():
    match = _make_match()
    para = _make_para()
    df = build_evidence_dataframe(
        match_results=[match],
        paragraphs_by_id={para.para_id: para},
        dates_by_para={},
        comparisons_by_para={},
        expediente_id="EXP001",
    )
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == EVIDENCE_COLUMNS
    assert len(df) == 1


def test_build_evidence_dataframe_empty_when_no_matches():
    df = build_evidence_dataframe(
        match_results=[],
        paragraphs_by_id={},
        dates_by_para={},
        comparisons_by_para={},
        expediente_id="EXP001",
    )
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 0


def test_merge_evidence_dataframes():
    match = _make_match()
    para = _make_para()
    df1 = build_evidence_dataframe([match], {para.para_id: para}, {}, {}, "EXP001")
    df2 = build_evidence_dataframe([match], {para.para_id: para}, {}, {}, "EXP002")
    merged = merge_evidence_dataframes([df1, df2])
    assert len(merged) == 2
    assert merged.index.tolist() == [0, 1]


def test_merge_empty_list():
    merged = merge_evidence_dataframes([])
    assert isinstance(merged, pd.DataFrame)
    assert list(merged.columns) == EVIDENCE_COLUMNS
