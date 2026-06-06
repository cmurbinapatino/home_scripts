"""
Natural Language Inference (NLI) for detecting entailment, contradiction, or neutrality
between paragraph pairs.

The model is loaded lazily and only invoked on high-similarity pairs to reduce cost.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.logging_utils import get_logger

logger = get_logger(__name__)

_NLI_PIPELINE = None
_LOADED_MODEL: str | None = None

_DEFAULT_MODEL = "cross-encoder/nli-MiniLM2-L6-H768"

# Label mapping from model output to canonical labels
_LABEL_MAP = {
    "entailment": "entailment",
    "contradiction": "contradiction",
    "neutral": "neutral",
    # Some models use these keys
    "ENTAILMENT": "entailment",
    "CONTRADICTION": "contradiction",
    "NEUTRAL": "neutral",
}


@dataclass
class NLIResult:
    premise: str
    hypothesis: str
    label: str           # "entailment" | "contradiction" | "neutral"
    score: float
    para_id_a: str
    para_id_b: str


def get_nli_pipeline(model_name: str = _DEFAULT_MODEL):
    """Lazy-load the HuggingFace NLI zero-shot classification pipeline."""
    global _NLI_PIPELINE, _LOADED_MODEL

    if _NLI_PIPELINE is not None and _LOADED_MODEL == model_name:
        return _NLI_PIPELINE

    try:
        from transformers import pipeline as hf_pipeline
    except ImportError as exc:
        raise RuntimeError(
            "transformers not installed. Run: pip install transformers torch"
        ) from exc

    logger.info("Loading NLI model: %s", model_name)
    _NLI_PIPELINE = hf_pipeline(
        "zero-shot-classification",
        model=model_name,
        device=-1,           # CPU; change to 0 for first GPU
    )
    _LOADED_MODEL = model_name
    logger.info("NLI model loaded")
    return _NLI_PIPELINE


def check_pair(
    premise: str,
    hypothesis: str,
    para_id_a: str,
    para_id_b: str,
    model_name: str = _DEFAULT_MODEL,
    max_length: int = 512,
) -> NLIResult:
    """
    Run a premise-hypothesis pair through the NLI model.
    Truncates inputs to max_length tokens on each side.
    Returns NLIResult with the highest-scoring label.
    """
    pipe = get_nli_pipeline(model_name)

    # Truncate at word level as a quick heuristic before tokenizer truncation
    premise_trunc = " ".join(premise.split()[:max_length])
    hypothesis_trunc = " ".join(hypothesis.split()[:max_length])

    try:
        output = pipe(
            premise_trunc,
            candidate_labels=["entailment", "contradiction", "neutral"],
            hypothesis_template="{}",
            multi_label=False,
        )
        # output["labels"][0] is the highest-scoring label
        raw_label = output["labels"][0]
        score = float(output["scores"][0])
    except Exception as exc:
        logger.warning("NLI inference failed: %s", exc)
        return NLIResult(
            premise=premise,
            hypothesis=hypothesis,
            label="neutral",
            score=0.0,
            para_id_a=para_id_a,
            para_id_b=para_id_b,
        )

    label = _LABEL_MAP.get(raw_label, "neutral")
    return NLIResult(
        premise=premise,
        hypothesis=hypothesis,
        label=label,
        score=score,
        para_id_a=para_id_a,
        para_id_b=para_id_b,
    )


def classify_comparison(
    similarity_score: float,
    nli_result: NLIResult | None,
    semantic_threshold: float = 0.75,
    entailment_threshold: float = 0.6,
    contradiction_threshold: float = 0.6,
) -> str:
    """
    Combine semantic similarity and NLI signals into a final classification.

    Returns one of:
      "similar"               — high similarity + entailment
      "posible_contradiccion" — high similarity + contradiction
      "posible_cambio_version"— high similarity + neutral NLI
      "neutral"               — low similarity
    """
    if similarity_score < semantic_threshold:
        return "neutral"

    if nli_result is None:
        # No NLI available: classify purely on similarity
        return "posible_cambio_version"

    if nli_result.label == "entailment" and nli_result.score >= entailment_threshold:
        return "similar"
    if nli_result.label == "contradiction" and nli_result.score >= contradiction_threshold:
        return "posible_contradiccion"

    return "posible_cambio_version"
