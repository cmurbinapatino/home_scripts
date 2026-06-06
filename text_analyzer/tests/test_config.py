"""Tests for src/core/config.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.config import (
    AppSettings,
    SearchTermsConfig,
    ThemeConfig,
    load_search_terms,
    load_settings,
)


def test_app_settings_defaults():
    s = AppSettings()
    assert s.project.name == "analisis_documental_juridico"
    assert s.ingestion.ocr_enabled is False
    assert s.nlp.spacy_model == "es_core_news_lg"


def test_load_settings_returns_defaults_when_file_absent(tmp_path):
    absent = tmp_path / "nonexistent.yaml"
    s = load_settings(absent)
    assert isinstance(s, AppSettings)
    assert s.project.language == "es"


def test_load_search_terms_returns_defaults_when_file_absent(tmp_path):
    absent = tmp_path / "nonexistent.json"
    st = load_search_terms(absent)
    assert isinstance(st, SearchTermsConfig)
    assert st.themes == []


def test_load_search_terms_from_real_config():
    # Uses the actual config file if present
    config_file = Path(__file__).resolve().parent.parent / "config" / "search_terms.json"
    if not config_file.exists():
        return  # Skip if config not present
    st = load_search_terms(config_file)
    assert len(st.themes) > 0
    theme_names = [t.name for t in st.themes]
    assert "conexion_servicio" in theme_names


def test_theme_config_exclusions_default():
    t = ThemeConfig(name="test")
    assert t.exclusions == []
    assert t.aliases == {}
