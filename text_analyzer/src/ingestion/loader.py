"""
Document loader: auto-detects file type and routes to the appropriate parser.

Supported formats: PDF, DOCX, TXT.
After parsing, text is normalised and an intermediate JSON is saved to
data/processed/ (controlled by settings.ingestion.save_intermediate_json).
"""

from __future__ import annotations

import json
from pathlib import Path

import orjson
from tqdm import tqdm

from src.core.config import AppSettings, load_settings
from src.core.logging_utils import get_logger
from src.core.paths import PATHS
from src.ingestion.docling_parser import (
    DocumentParseError,
    ParsedDocument,
    ParsedPage,
    parse_docx_fallback,
    parse_with_docling,
)
from src.ingestion.normalizers import normalize_text

logger = get_logger(__name__)


class UnsupportedFormatError(Exception):
    """Raised for file extensions not in the supported list."""


class DocumentLoadError(Exception):
    """Raised when a document cannot be loaded after all fallbacks."""


_FORMAT_MAP = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".doc": "docx",
    ".txt": "txt",
    ".text": "txt",
}


def detect_format(file_path: Path) -> str:
    """Return 'pdf', 'docx', or 'txt' based on the file suffix."""
    suffix = file_path.suffix.lower()
    fmt = _FORMAT_MAP.get(suffix)
    if fmt is None:
        raise UnsupportedFormatError(
            f"Unsupported file extension '{suffix}' for {file_path.name}"
        )
    return fmt


def _load_txt(file_path: Path) -> ParsedDocument:
    """Load a plain text file as a single-page document."""
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise DocumentLoadError(f"Cannot read {file_path.name}: {exc}") from exc

    text = normalize_text(text)
    page = ParsedPage(page_number=1, blocks=text.split("\n\n"))
    return ParsedDocument(
        source_path=file_path,
        doc_id=file_path.stem,
        pages=[page],
        metadata={},
    )


def _normalize_document(doc: ParsedDocument) -> ParsedDocument:
    """Apply text normalisation to all blocks in all pages (in-place)."""
    for page in doc.pages:
        page.blocks = [normalize_text(b) for b in page.blocks if normalize_text(b)]
    return doc


def _save_intermediate_json(doc: ParsedDocument, settings: AppSettings) -> None:
    """Persist the parsed document as JSON to data/processed/."""
    out_path = PATHS.processed_json(doc.doc_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "doc_id": doc.doc_id,
        "source_path": str(doc.source_path),
        "page_count": doc.page_count,
        "metadata": doc.metadata,
        "pages": [
            {
                "page_number": page.page_number,
                "blocks": page.blocks,
            }
            for page in doc.pages
        ],
    }
    out_path.write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))
    logger.debug("Saved intermediate JSON: %s", out_path.name)


def load_intermediate_json(doc_id: str) -> ParsedDocument:
    """Reload a previously processed document from data/processed/."""
    json_path = PATHS.processed_json(doc_id)
    if not json_path.exists():
        raise DocumentLoadError(f"No processed JSON for doc_id '{doc_id}'")

    data = orjson.loads(json_path.read_bytes())
    pages = [
        ParsedPage(page_number=p["page_number"], blocks=p["blocks"])
        for p in data.get("pages", [])
    ]
    return ParsedDocument(
        source_path=Path(data["source_path"]),
        doc_id=data["doc_id"],
        pages=pages,
        metadata=data.get("metadata", {}),
    )


def load_document(
    file_path: Path,
    ocr_enabled: bool = False,
    settings: AppSettings | None = None,
) -> ParsedDocument:
    """
    Load a single document, normalise its text, and optionally save to
    data/processed/.

    Routing:
      PDF  -> docling
      DOCX -> docling, with python-docx as fallback
      TXT  -> plain text reader
    """
    if settings is None:
        settings = load_settings()

    fmt = detect_format(file_path)
    logger.info("Loading [%s] %s", fmt.upper(), file_path.name)

    doc: ParsedDocument
    if fmt == "pdf":
        try:
            doc = parse_with_docling(file_path, ocr_enabled=ocr_enabled)
        except DocumentParseError as exc:
            raise DocumentLoadError(str(exc)) from exc

    elif fmt == "docx":
        try:
            doc = parse_with_docling(file_path, ocr_enabled=ocr_enabled)
        except DocumentParseError:
            logger.warning(
                "docling failed on %s, trying python-docx fallback", file_path.name
            )
            try:
                doc = parse_docx_fallback(file_path)
            except DocumentParseError as exc:
                raise DocumentLoadError(str(exc)) from exc

    else:  # txt
        doc = _load_txt(file_path)

    doc = _normalize_document(doc)

    if settings.ingestion.save_intermediate_json:
        _save_intermediate_json(doc, settings)

    return doc


def load_directory(
    input_dir: Path | None = None,
    ocr_enabled: bool = False,
    settings: AppSettings | None = None,
) -> list[ParsedDocument]:
    """
    Load all supported files in input_dir.
    Unsupported formats are skipped with a warning; parse errors are logged
    and skipped without stopping the pipeline.
    """
    if settings is None:
        settings = load_settings()
    if input_dir is None:
        input_dir = PATHS.input_dir

    supported = set(settings.ingestion.supported_extensions)
    files = sorted(
        f for f in input_dir.iterdir() if f.is_file() and f.suffix.lower() in supported
    )

    if not files:
        logger.warning("No supported files found in %s", input_dir)
        return []

    documents: list[ParsedDocument] = []
    for file_path in tqdm(files, desc="Loading documents", unit="doc"):
        try:
            doc = load_document(file_path, ocr_enabled=ocr_enabled, settings=settings)
            documents.append(doc)
        except (UnsupportedFormatError, DocumentLoadError) as exc:
            logger.error("Skipping %s: %s", file_path.name, exc)

    logger.info("Loaded %d/%d document(s)", len(documents), len(files))
    return documents
