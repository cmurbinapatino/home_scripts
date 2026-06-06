"""
Configuration loading and Pydantic models for project settings and search terms.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import orjson
import yaml
from pydantic import BaseModel, Field


# ── Settings models ────────────────────────────────────────────────────────────

class ProjectConfig(BaseModel):
    name: str = "analisis_documental_juridico"
    language: str = "es"
    version: str = "1.0"
    expediente_id: str = ""


class PathsConfig(BaseModel):
    input_dir: str = "data/input"
    processed_dir: str = "data/processed"
    exports_dir: str = "data/exports"
    cache_dir: str = "data/cache"


class IngestionConfig(BaseModel):
    supported_extensions: list[str] = [".pdf", ".docx", ".txt"]
    ocr_enabled: bool = False
    save_intermediate_json: bool = True


class NLPConfig(BaseModel):
    spacy_model: str = "es_core_news_lg"
    min_paragraph_tokens: int = 5
    max_paragraph_chars: int = 4000


class SemanticConfig(BaseModel):
    model_name: str = "paraphrase-multilingual-mpnet-base-v2"
    similarity_threshold: float = 0.75
    lazy_load: bool = True


class NLIConfig(BaseModel):
    model_name: str = "cross-encoder/nli-MiniLM2-L6-H768"
    entailment_threshold: float = 0.6
    contradiction_threshold: float = 0.6
    lazy_load: bool = True


class ExportConfig(BaseModel):
    csv_encoding: str = "utf-8-sig"
    excel_sheet_name: str = "evidencia"
    json_indent: int = 2


class LoggingConfig(BaseModel):
    level: str = "INFO"
    log_to_file: bool = True
    log_file: str = "data/cache/pipeline.log"


class OptionalModulesConfig(BaseModel):
    heideltime_enabled: bool = False
    opensearch_enabled: bool = False
    diff_match_patch_enabled: bool = False


class AppSettings(BaseModel):
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    ingestion: IngestionConfig = Field(default_factory=IngestionConfig)
    nlp: NLPConfig = Field(default_factory=NLPConfig)
    semantic: SemanticConfig = Field(default_factory=SemanticConfig)
    nli: NLIConfig = Field(default_factory=NLIConfig)
    export: ExportConfig = Field(default_factory=ExportConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    optional_modules: OptionalModulesConfig = Field(default_factory=OptionalModulesConfig)


# ── Search terms models ────────────────────────────────────────────────────────

class ThemeConfig(BaseModel):
    name: str
    priority: str = "media"
    keywords: list[str] = []
    phrases: list[str] = []
    regex: list[str] = []
    aliases: dict[str, list[str]] = {}
    tags: list[str] = []
    actors: list[str] = []
    exclusions: list[str] = []


class SearchTermsConfig(BaseModel):
    metadata: dict[str, Any] = {}
    themes: list[ThemeConfig] = []
    actors: list[str] = []
    exclude_terms: list[str] = []


# ── Loader functions ───────────────────────────────────────────────────────────

def load_settings(settings_path: Path | None = None) -> AppSettings:
    """Load settings.yaml into AppSettings; returns defaults if file is absent."""
    from src.core.paths import PATHS

    path = settings_path or PATHS.settings_file
    if not path.exists():
        return AppSettings()

    with open(path, encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}

    return AppSettings.model_validate(raw)


def load_search_terms(search_terms_path: Path | None = None) -> SearchTermsConfig:
    """Load search_terms.json into SearchTermsConfig; returns defaults if absent."""
    from src.core.paths import PATHS

    path = search_terms_path or PATHS.search_terms_file
    if not path.exists():
        return SearchTermsConfig()

    raw: dict[str, Any] = orjson.loads(path.read_bytes())
    return SearchTermsConfig.model_validate(raw)
