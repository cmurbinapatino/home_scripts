"""
Structured document parsing via docling.

OCR is disabled by default. Pass ocr_enabled=True only when the PDF is image-only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.core.logging_utils import get_logger

logger = get_logger(__name__)


class DocumentParseError(Exception):
    """Raised when docling cannot parse a document."""


@dataclass
class ParsedPage:
    page_number: int
    blocks: list[str] = field(default_factory=list)

    @property
    def raw_text(self) -> str:
        return "\n".join(self.blocks)


@dataclass
class ParsedDocument:
    source_path: Path
    doc_id: str
    pages: list[ParsedPage] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def full_text(self) -> str:
        return "\n\n".join(page.raw_text for page in self.pages)

    @property
    def page_count(self) -> int:
        return len(self.pages)


def parse_with_docling(file_path: Path, ocr_enabled: bool = False) -> ParsedDocument:
    """
    Parse a PDF or DOCX with docling's DocumentConverter.

    OCR pipeline is disabled by default (do_ocr=False).
    Table structure detection is always on — it helps preserve layout context
    even when we only extract text.
    """
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as exc:
        raise DocumentParseError(
            "docling is not installed. Run: pip install docling"
        ) from exc

    logger.info("Parsing with docling: %s (ocr=%s)", file_path.name, ocr_enabled)

    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = ocr_enabled
    pipeline_options.do_table_structure = True

    try:
        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
            }
        )
        result = converter.convert(str(file_path))
    except Exception as exc:
        raise DocumentParseError(f"docling failed on {file_path.name}: {exc}") from exc

    doc = result.document
    doc_id = file_path.stem

    # Build page map: page_no -> list of text blocks
    page_map: dict[int, list[str]] = {}

    try:
        from docling_core.types.doc import TextItem

        for item, _ in doc.iterate_items():
            if isinstance(item, TextItem) and item.text.strip():
                prov = item.prov[0] if item.prov else None
                page_no = prov.page_no if prov else 1
                page_map.setdefault(page_no, []).append(item.text.strip())
    except Exception:
        # Fallback: export to markdown and use that as a single block
        md_text = doc.export_to_markdown()
        page_map[1] = [md_text]

    pages = [
        ParsedPage(page_number=pg, blocks=blocks)
        for pg, blocks in sorted(page_map.items())
    ]

    if not pages:
        logger.warning("docling returned no text blocks for %s", file_path.name)
        pages = [ParsedPage(page_number=1, blocks=[])]

    metadata: dict = {}
    try:
        if hasattr(doc, "description") and doc.description:
            metadata["title"] = getattr(doc.description, "title", "")
    except Exception:
        pass

    logger.info("Parsed %d page(s) from %s", len(pages), file_path.name)
    return ParsedDocument(
        source_path=file_path,
        doc_id=doc_id,
        pages=pages,
        metadata=metadata,
    )


def parse_docx_fallback(file_path: Path) -> ParsedDocument:
    """
    python-docx fallback for DOCX files that docling fails to parse.
    Groups paragraphs into a single page; preserves paragraph boundaries.
    """
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:
        raise DocumentParseError(
            "python-docx is not installed. Run: pip install python-docx"
        ) from exc

    logger.info("Parsing DOCX with python-docx fallback: %s", file_path.name)
    try:
        docx = DocxDocument(str(file_path))
    except Exception as exc:
        raise DocumentParseError(
            f"python-docx failed on {file_path.name}: {exc}"
        ) from exc

    blocks = [p.text.strip() for p in docx.paragraphs if p.text.strip()]
    pages = [ParsedPage(page_number=1, blocks=blocks)]

    return ParsedDocument(
        source_path=file_path,
        doc_id=file_path.stem,
        pages=pages,
        metadata={},
    )
