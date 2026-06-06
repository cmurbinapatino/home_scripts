"""
Semantic similarity search using sentence-transformers.

The model (~1 GB) is loaded lazily on first use and cached for the process lifetime.
"""

from __future__ import annotations

import numpy as np

from src.core.logging_utils import get_logger

logger = get_logger(__name__)

_ENCODER = None
_LOADED_MODEL: str | None = None


def get_encoder(model_name: str = "paraphrase-multilingual-mpnet-base-v2"):
    """Lazy-load and cache the sentence transformer model."""
    global _ENCODER, _LOADED_MODEL

    if _ENCODER is not None and _LOADED_MODEL == model_name:
        return _ENCODER

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers not installed. Run: pip install sentence-transformers"
        ) from exc

    logger.info("Loading sentence-transformers model: %s", model_name)
    _ENCODER = SentenceTransformer(model_name)
    _LOADED_MODEL = model_name
    logger.info("Sentence-transformers model loaded")
    return _ENCODER


def embed_paragraphs(
    texts: list[str],
    model_name: str = "paraphrase-multilingual-mpnet-base-v2",
    batch_size: int = 32,
) -> np.ndarray:
    """
    Encode a list of paragraph texts.
    Returns float32 ndarray of shape (N, embedding_dim).
    """
    encoder = get_encoder(model_name)
    embeddings = encoder.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return embeddings.astype(np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two 1-D normalised vectors."""
    # Vectors are already L2-normalised by encode(normalize_embeddings=True)
    return float(np.dot(a, b))


def find_similar_paragraphs(
    query_text: str,
    corpus_texts: list[str],
    threshold: float = 0.75,
    top_k: int = 10,
    model_name: str = "paraphrase-multilingual-mpnet-base-v2",
) -> list[tuple[int, float]]:
    """
    Embed query and corpus; return (corpus_index, score) pairs above threshold,
    sorted descending by score.
    """
    if not corpus_texts:
        return []

    all_texts = [query_text] + corpus_texts
    all_embeddings = embed_paragraphs(all_texts, model_name=model_name)

    query_emb = all_embeddings[0]
    corpus_emb = all_embeddings[1:]

    scores = corpus_emb @ query_emb  # dot product on normalized vectors = cosine sim

    results = [
        (idx, float(score))
        for idx, score in enumerate(scores)
        if float(score) >= threshold
    ]
    results.sort(key=lambda x: x[1], reverse=True)
    return results[:top_k]


def compare_paragraph_lists(
    paragraphs_a: list[str],
    paragraphs_b: list[str],
    threshold: float = 0.75,
    model_name: str = "paraphrase-multilingual-mpnet-base-v2",
) -> list[tuple[int, int, float]]:
    """
    Cross-compare two paragraph lists.
    Returns (idx_a, idx_b, score) for all pairs above threshold,
    sorted descending by score.
    """
    if not paragraphs_a or not paragraphs_b:
        return []

    emb_a = embed_paragraphs(paragraphs_a, model_name=model_name)
    emb_b = embed_paragraphs(paragraphs_b, model_name=model_name)

    similarity_matrix = emb_a @ emb_b.T  # shape (len_a, len_b)

    results: list[tuple[int, int, float]] = []
    for i in range(len(paragraphs_a)):
        for j in range(len(paragraphs_b)):
            score = float(similarity_matrix[i, j])
            if score >= threshold:
                results.append((i, j, score))

    results.sort(key=lambda x: x[2], reverse=True)
    return results
