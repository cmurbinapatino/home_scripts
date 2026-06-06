"""
Document comparison engine.

Combines three layers of comparison:
  1. Semantic similarity (sentence-transformers)
  2. NLI classification (transformers) — only on high-similarity pairs
  3. Literal diff (diff-match-patch) — optional, off by default
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.config import AppSettings
from src.core.logging_utils import get_logger
from src.nlp.contradiction_checker import NLIResult, check_pair, classify_comparison
from src.nlp.semantic_search import compare_paragraph_lists

logger = get_logger(__name__)


@dataclass
class ComparisonResult:
    doc_id_a: str
    doc_id_b: str
    para_id_a: str
    para_id_b: str
    similarity_score: float
    nli_label: str | None
    nli_score: float | None
    classification: str
    literal_diff: str | None = None    # populated only when diff_match_patch enabled


def _compute_literal_diff(text_a: str, text_b: str) -> str | None:
    """Return a human-readable diff if diff-match-patch is installed."""
    try:
        import diff_match_patch as dmp_module

        dmp = dmp_module.diff_match_patch()
        diffs = dmp.diff_main(text_a, text_b)
        dmp.diff_cleanupSemantic(diffs)
        return dmp.diff_prettyHtml(diffs)
    except ImportError:
        return None
    except Exception as exc:
        logger.debug("diff-match-patch error: %s", exc)
        return None


def compare_documents(
    doc_a_paragraphs: list,  # list[Paragraph]
    doc_b_paragraphs: list,
    settings: AppSettings,
    run_nli: bool = True,
    run_diff: bool = False,
) -> list[ComparisonResult]:
    """
    Compare two documents paragraph-by-paragraph.

    1. Compute semantic similarity for all cross-pairs above threshold.
    2. For high-similarity pairs, optionally run NLI.
    3. Optionally compute literal diff for changed/contradicted pairs.
    """
    doc_id_a = doc_a_paragraphs[0].doc_id if doc_a_paragraphs else "doc_a"
    doc_id_b = doc_b_paragraphs[0].doc_id if doc_b_paragraphs else "doc_b"

    texts_a = [p.text for p in doc_a_paragraphs]
    texts_b = [p.text for p in doc_b_paragraphs]

    threshold = settings.semantic.similarity_threshold

    logger.info(
        "Comparing %s (%d paras) vs %s (%d paras) — threshold=%.2f",
        doc_id_a, len(texts_a), doc_id_b, len(texts_b), threshold,
    )

    similar_pairs = compare_paragraph_lists(
        texts_a, texts_b, threshold=threshold, model_name=settings.semantic.model_name
    )

    results: list[ComparisonResult] = []

    for idx_a, idx_b, sim_score in similar_pairs:
        para_a = doc_a_paragraphs[idx_a]
        para_b = doc_b_paragraphs[idx_b]

        nli_result: NLIResult | None = None
        if run_nli:
            try:
                nli_result = check_pair(
                    premise=para_a.text,
                    hypothesis=para_b.text,
                    para_id_a=para_a.para_id,
                    para_id_b=para_b.para_id,
                    model_name=settings.nli.model_name,
                )
            except Exception as exc:
                logger.warning("NLI check failed for pair (%s, %s): %s",
                               para_a.para_id, para_b.para_id, exc)

        classification = classify_comparison(
            similarity_score=sim_score,
            nli_result=nli_result,
            semantic_threshold=threshold,
            entailment_threshold=settings.nli.entailment_threshold,
            contradiction_threshold=settings.nli.contradiction_threshold,
        )

        literal_diff: str | None = None
        if run_diff and settings.optional_modules.diff_match_patch_enabled:
            if classification in ("posible_contradiccion", "posible_cambio_version"):
                literal_diff = _compute_literal_diff(para_a.text, para_b.text)

        results.append(
            ComparisonResult(
                doc_id_a=doc_id_a,
                doc_id_b=doc_id_b,
                para_id_a=para_a.para_id,
                para_id_b=para_b.para_id,
                similarity_score=sim_score,
                nli_label=nli_result.label if nli_result else None,
                nli_score=nli_result.score if nli_result else None,
                classification=classification,
                literal_diff=literal_diff,
            )
        )

    logger.info(
        "Comparison complete: %d pair(s) above threshold, %d result(s)",
        len(similar_pairs), len(results),
    )
    return results


def compare_all_in_expediente(
    paragraphs_map: dict[str, list],  # doc_id -> list[Paragraph]
    settings: AppSettings,
    run_nli: bool = True,
    run_diff: bool = False,
) -> list[ComparisonResult]:
    """Compare every unique document pair within the same expediente."""
    doc_ids = list(paragraphs_map.keys())
    all_results: list[ComparisonResult] = []

    for i in range(len(doc_ids)):
        for j in range(i + 1, len(doc_ids)):
            pair_results = compare_documents(
                doc_a_paragraphs=paragraphs_map[doc_ids[i]],
                doc_b_paragraphs=paragraphs_map[doc_ids[j]],
                settings=settings,
                run_nli=run_nli,
                run_diff=run_diff,
            )
            all_results.extend(pair_results)

    return all_results
