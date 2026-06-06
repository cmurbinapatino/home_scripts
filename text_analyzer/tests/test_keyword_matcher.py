"""Tests for src/nlp/keyword_matcher.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.config import SearchTermsConfig, ThemeConfig
from src.nlp.keyword_matcher import KeywordMatcher, MatchResult


def _make_search_terms(keywords=None, phrases=None, regex=None, exclusions=None, actors=None):
    theme = ThemeConfig(
        name="test_theme",
        priority="alta",
        keywords=keywords or [],
        phrases=phrases or [],
        regex=regex or [],
        exclusions=exclusions or [],
        aliases={},
        tags=[],
        actors=[],
    )
    return SearchTermsConfig(
        themes=[theme],
        actors=actors or [],
        exclude_terms=[],
    )


def _make_para(para_id="doc1_p001_par0000", text="", doc_id="doc1", page=1):
    from src.analysis.paragraph_extractor import Paragraph
    return Paragraph(para_id=para_id, doc_id=doc_id, page_number=page, para_index=0, text=text)


def test_keyword_match_basic():
    st = _make_search_terms(keywords=["conexión"])
    matcher = KeywordMatcher(st)
    para = _make_para(text="La empresa negó la conexión al servicio.")
    results = matcher.match_paragraph(para.para_id, para.text, para.doc_id, para.page_number)
    assert len(results) == 1
    assert results[0].term_detected == "conexión"
    assert results[0].paragraph_text == para.text


def test_phrase_match():
    st = _make_search_terms(phrases=["imposibilidad de conexión"])
    matcher = KeywordMatcher(st)
    para = _make_para(text="Se declaró imposibilidad de conexión según norma.")
    results = matcher.match_paragraph(para.para_id, para.text, para.doc_id, para.page_number)
    assert any(r.match_type == "phrase" for r in results)


def test_regex_match():
    st = _make_search_terms(regex=[r"Radicado\s+N[°º]?\s*\d+"])
    matcher = KeywordMatcher(st)
    para = _make_para(text="Según el Radicado N° 12345 presentado.")
    results = matcher.match_paragraph(para.para_id, para.text, para.doc_id, para.page_number)
    assert any(r.match_type == "regex" for r in results)


def test_exclusion_filters_paragraph():
    st = _make_search_terms(keywords=["conexión"], exclusions=["no aplica"])
    matcher = KeywordMatcher(st)
    para = _make_para(text="La conexión no aplica en este caso.")
    results = matcher.match_paragraph(para.para_id, para.text, para.doc_id, para.page_number)
    assert results == []


def test_actor_detection():
    st = _make_search_terms(keywords=["tutela"], actors=["ESPO"])
    matcher = KeywordMatcher(st)
    para = _make_para(text="La tutela fue interpuesta contra ESPO por incumplimiento.")
    results = matcher.match_paragraph(para.para_id, para.text, para.doc_id, para.page_number)
    assert any(r.actor_mentioned == "ESPO" for r in results)


def test_no_false_partial_word_match():
    # "red" should not match "redacción"
    st = _make_search_terms(keywords=["red"])
    matcher = KeywordMatcher(st)
    para = _make_para(text="La redacción del documento fue revisada.")
    results = matcher.match_paragraph(para.para_id, para.text, para.doc_id, para.page_number)
    assert results == []


def test_match_document_returns_flat_list():
    st = _make_search_terms(keywords=["acueducto", "servicio"])
    matcher = KeywordMatcher(st)
    paras = [
        _make_para("d1_p001_par0000", "La empresa de acueducto respondió.", "d1"),
        _make_para("d1_p001_par0001", "El servicio fue cortado.", "d1"),
        _make_para("d1_p001_par0002", "Sin relevancia jurídica.", "d1"),
    ]
    results = matcher.match_document(paras, doc_id="d1")
    assert isinstance(results, list)
    assert all(isinstance(r, MatchResult) for r in results)
    assert len(results) >= 2
