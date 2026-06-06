"""
Keyword, phrase, and regex matching against paragraph text.

Always returns the full paragraph — never a substring match.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.core.config import SearchTermsConfig, ThemeConfig
from src.core.logging_utils import get_logger

logger = get_logger(__name__)


@dataclass
class MatchResult:
    doc_id: str
    page_number: int
    para_id: str
    theme: str
    term_detected: str
    match_type: str          # "keyword" | "phrase" | "regex" | "alias"
    paragraph_text: str
    actor_mentioned: str = ""
    priority: str = "media"
    tags: list[str] = field(default_factory=list)


def _word_boundary_pattern(term: str) -> re.Pattern:
    """Compile a case-insensitive word-boundary regex for a keyword."""
    escaped = re.escape(term)
    return re.compile(r"\b" + escaped + r"\b", re.IGNORECASE | re.UNICODE)


def _detect_actors(text: str, actors: list[str]) -> str:
    """Return the first actor found in the text (empty string if none)."""
    text_lower = text.lower()
    for actor in actors:
        pattern = _word_boundary_pattern(actor)
        if pattern.search(text):
            return actor
    return ""


class KeywordMatcher:
    """Match search terms from SearchTermsConfig against paragraph text."""

    def __init__(self, search_terms: SearchTermsConfig) -> None:
        self._terms = search_terms
        self._compiled: dict[str, list[tuple[str, re.Pattern, str, str]]] = {}
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Pre-compile all keyword, phrase, alias, and regex patterns per theme."""
        for theme in self._terms.themes:
            patterns: list[tuple[str, re.Pattern, str, str]] = []

            for kw in theme.keywords:
                patterns.append((kw, _word_boundary_pattern(kw), "keyword", theme.name))

            for phrase in theme.phrases:
                escaped = re.escape(phrase)
                patterns.append(
                    (phrase, re.compile(escaped, re.IGNORECASE | re.UNICODE), "phrase", theme.name)
                )

            for original, aliases in theme.aliases.items():
                for alias in aliases:
                    patterns.append(
                        (alias, _word_boundary_pattern(alias), "alias", theme.name)
                    )

            for rx_str in theme.regex:
                try:
                    compiled_rx = re.compile(rx_str, re.IGNORECASE | re.UNICODE)
                    patterns.append((rx_str, compiled_rx, "regex", theme.name))
                except re.error as exc:
                    logger.warning("Invalid regex in theme '%s': %s — %s", theme.name, rx_str, exc)

            self._compiled[theme.name] = patterns

    def _is_excluded(self, text: str, theme: ThemeConfig) -> bool:
        """Return True if any exclusion term is present in the paragraph."""
        text_lower = text.lower()
        return any(excl.lower() in text_lower for excl in theme.exclusions)

    def match_paragraph(
        self,
        para_id: str,
        paragraph_text: str,
        doc_id: str,
        page_number: int,
    ) -> list[MatchResult]:
        """
        Check all themes against one paragraph.
        Returns one MatchResult per (theme, term) hit.
        """
        results: list[MatchResult] = []
        all_actors = self._terms.actors

        for theme in self._terms.themes:
            if self._is_excluded(paragraph_text, theme):
                continue

            seen_terms: set[str] = set()
            theme_actors = theme.actors + all_actors

            for term, pattern, match_type, theme_name in self._compiled.get(theme.name, []):
                if term in seen_terms:
                    continue
                if pattern.search(paragraph_text):
                    seen_terms.add(term)
                    actor = _detect_actors(paragraph_text, theme_actors)
                    results.append(
                        MatchResult(
                            doc_id=doc_id,
                            page_number=page_number,
                            para_id=para_id,
                            theme=theme_name,
                            term_detected=term,
                            match_type=match_type,
                            paragraph_text=paragraph_text,
                            actor_mentioned=actor,
                            priority=theme.priority,
                            tags=list(theme.tags),
                        )
                    )

        return results

    def match_document(
        self,
        paragraphs: list,  # list[Paragraph] — avoid circular import
        doc_id: str,
    ) -> list[MatchResult]:
        """Run match_paragraph over all paragraphs; return flat list."""
        results: list[MatchResult] = []
        for para in paragraphs:
            hits = self.match_paragraph(
                para_id=para.para_id,
                paragraph_text=para.text,
                doc_id=doc_id,
                page_number=para.page_number,
            )
            results.extend(hits)
        logger.debug("Document %s: %d match(es) found", doc_id, len(results))
        return results
