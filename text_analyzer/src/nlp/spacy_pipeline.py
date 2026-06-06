"""
spaCy model loader with module-level singleton caching.

The 500 MB+ model is loaded once per process and reused across all calls.
"""

from __future__ import annotations

from src.core.logging_utils import get_logger

logger = get_logger(__name__)

_NLP_INSTANCE = None
_LOADED_MODEL: str | None = None


def get_nlp(model_name: str = "es_core_news_lg"):
    """
    Load and cache the spaCy model.
    Subsequent calls with the same model name return the cached instance.
    """
    global _NLP_INSTANCE, _LOADED_MODEL

    if _NLP_INSTANCE is not None and _LOADED_MODEL == model_name:
        return _NLP_INSTANCE

    try:
        import spacy
    except ImportError as exc:
        raise RuntimeError(
            "spaCy is not installed. Run: pip install spacy"
        ) from exc

    logger.info("Loading spaCy model: %s", model_name)
    try:
        # Keep parser (sentence segmentation) and ner (DATE entities).
        # Disable lemmatizer to save memory — not needed here.
        _NLP_INSTANCE = spacy.load(model_name, disable=["lemmatizer"])
    except OSError:
        raise RuntimeError(
            f"spaCy model '{model_name}' not found. "
            f"Run: python -m spacy download {model_name}"
        )

    _LOADED_MODEL = model_name
    logger.info("spaCy model loaded: %s", model_name)
    return _NLP_INSTANCE


def process_text(text: str, model_name: str = "es_core_news_lg"):
    """Run the cached spaCy pipeline on a text string and return a Doc."""
    nlp = get_nlp(model_name)
    return nlp(text)
