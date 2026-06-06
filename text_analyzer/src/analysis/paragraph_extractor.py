"""
Paragraph segmentation with unique ID assignment.

Each paragraph gets a globally unique ID: {doc_id}_p{page:03d}_par{idx:04d}
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.core.logging_utils import get_logger
from src.ingestion.docling_parser import ParsedDocument

logger = get_logger(__name__)

# Split on two or more consecutive newlines
_PARA_SPLIT_RE = re.compile(r"\n{2,}")


@dataclass
class Paragraph:
    para_id: str
    doc_id: str
    page_number: int
    para_index: int           # sequential index across the whole document
    text: str
    sentences: list[str] = field(default_factory=list)
    token_count: int = 0


def _split_into_sentences(doc) -> list[str]:
    """Extract sentence strings from a spaCy Doc."""
    return [sent.text.strip() for sent in doc.sents if sent.text.strip()]


def _chunk_long_paragraph(
    text: str, max_chars: int, nlp
) -> list[str]:
    """
    Split a paragraph that exceeds max_chars at sentence boundaries.
    Falls back to hard splitting at max_chars if sentence splitting isn't enough.
    """
    if len(text) <= max_chars:
        return [text]

    doc = nlp(text)
    sentences = [s.text.strip() for s in doc.sents if s.text.strip()]

    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for sent in sentences:
        if current_len + len(sent) + 1 > max_chars and current_parts:
            chunks.append(" ".join(current_parts))
            current_parts = [sent]
            current_len = len(sent)
        else:
            current_parts.append(sent)
            current_len += len(sent) + 1

    if current_parts:
        chunks.append(" ".join(current_parts))

    return chunks if chunks else [text[:max_chars]]


def extract_paragraphs(
    parsed_doc: ParsedDocument,
    nlp,
    min_tokens: int = 5,
    max_chars: int = 4000,
) -> list[Paragraph]:
    """
    Segment a ParsedDocument into Paragraph objects.

    Per page, each block is split on double-newlines to get paragraph candidates.
    Candidates shorter than min_tokens are discarded.
    Candidates longer than max_chars are chunked at sentence boundaries.
    Each paragraph is processed with spaCy for sentence splitting and token count.
    """
    paragraphs: list[Paragraph] = []
    doc_id = parsed_doc.doc_id
    global_idx = 0

    for page in parsed_doc.pages:
        for block in page.blocks:
            block = block.strip()
            if not block:
                continue

            # Split block on paragraph boundaries
            candidates = [c.strip() for c in _PARA_SPLIT_RE.split(block) if c.strip()]

            for candidate in candidates:
                # Chunk if needed
                chunks = _chunk_long_paragraph(candidate, max_chars, nlp)

                for chunk in chunks:
                    spacy_doc = nlp(chunk)
                    token_count = len([t for t in spacy_doc if not t.is_space])

                    if token_count < min_tokens:
                        continue

                    sentences = _split_into_sentences(spacy_doc)
                    para_id = f"{doc_id}_p{page.page_number:03d}_par{global_idx:04d}"

                    paragraphs.append(
                        Paragraph(
                            para_id=para_id,
                            doc_id=doc_id,
                            page_number=page.page_number,
                            para_index=global_idx,
                            text=chunk,
                            sentences=sentences,
                            token_count=token_count,
                        )
                    )
                    global_idx += 1

    logger.debug("Extracted %d paragraph(s) from %s", len(paragraphs), doc_id)
    return paragraphs


def paragraphs_to_dict(paragraphs: list[Paragraph]) -> list[dict]:
    """Serialize paragraphs for JSON intermediate storage."""
    return [
        {
            "para_id": p.para_id,
            "doc_id": p.doc_id,
            "page_number": p.page_number,
            "para_index": p.para_index,
            "text": p.text,
            "sentences": p.sentences,
            "token_count": p.token_count,
        }
        for p in paragraphs
    ]


def paragraphs_from_dict(data: list[dict]) -> list[Paragraph]:
    """Deserialize paragraphs from a list of dicts (loaded from JSON)."""
    return [
        Paragraph(
            para_id=d["para_id"],
            doc_id=d["doc_id"],
            page_number=d["page_number"],
            para_index=d["para_index"],
            text=d["text"],
            sentences=d.get("sentences", []),
            token_count=d.get("token_count", 0),
        )
        for d in data
    ]
