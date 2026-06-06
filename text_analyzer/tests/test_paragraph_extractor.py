"""Tests for src/analysis/paragraph_extractor.py"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.analysis.paragraph_extractor import (
    Paragraph,
    extract_paragraphs,
    paragraphs_from_dict,
    paragraphs_to_dict,
)
from src.ingestion.docling_parser import ParsedDocument, ParsedPage


def _make_doc(blocks_per_page: list[list[str]], doc_id: str = "doc1") -> ParsedDocument:
    pages = [
        ParsedPage(page_number=i + 1, blocks=blocks)
        for i, blocks in enumerate(blocks_per_page)
    ]
    return ParsedDocument(source_path=Path("dummy.pdf"), doc_id=doc_id, pages=pages)


@pytest.fixture(scope="module")
def nlp():
    """Load spaCy once for all tests in this module."""
    try:
        import spacy
        return spacy.load("es_core_news_lg", disable=["lemmatizer"])
    except Exception:
        pytest.skip("spaCy es_core_news_lg not available")


def test_basic_extraction(nlp):
    doc = _make_doc([["Este es el primer párrafo del documento.\n\nEste es el segundo párrafo con más texto."]])
    paragraphs = extract_paragraphs(doc, nlp, min_tokens=3)
    assert len(paragraphs) >= 1
    assert all(isinstance(p, Paragraph) for p in paragraphs)


def test_para_id_format(nlp):
    doc = _make_doc([["Un párrafo de prueba con suficientes palabras para pasar el filtro."]])
    paragraphs = extract_paragraphs(doc, nlp, min_tokens=3)
    assert len(paragraphs) >= 1
    # ID must follow pattern {doc_id}_p{page:03d}_par{idx:04d}
    assert paragraphs[0].para_id.startswith("doc1_p001_par")


def test_min_tokens_filter(nlp):
    doc = _make_doc([["Ok.\n\nEste párrafo sí tiene suficientes tokens para pasar el filtro mínimo."]])
    paragraphs = extract_paragraphs(doc, nlp, min_tokens=8)
    # Short "Ok." paragraph should be filtered out
    texts = [p.text for p in paragraphs]
    assert not any(t.strip() == "Ok." for t in texts)


def test_serialization_round_trip(nlp):
    doc = _make_doc([["Un texto de ejemplo con contenido jurídico relevante para las pruebas."]])
    original = extract_paragraphs(doc, nlp, min_tokens=3)
    serialized = paragraphs_to_dict(original)
    restored = paragraphs_from_dict(serialized)

    assert len(original) == len(restored)
    for orig, rest in zip(original, restored):
        assert orig.para_id == rest.para_id
        assert orig.text == rest.text
        assert orig.page_number == rest.page_number


def test_multipage_para_ids(nlp):
    doc = _make_doc([
        ["Párrafo de la página uno con texto suficiente para pasar el filtro."],
        ["Párrafo de la página dos con texto suficiente para el análisis."],
    ])
    paragraphs = extract_paragraphs(doc, nlp, min_tokens=3)
    page_numbers = {p.page_number for p in paragraphs}
    assert 1 in page_numbers
    assert 2 in page_numbers
