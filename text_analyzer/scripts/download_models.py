"""
Download all NLP models required by the pipeline.

Run once after installing dependencies:
    python scripts/download_models.py

Downloads:
  1. spaCy es_core_news_lg
  2. sentence-transformers paraphrase-multilingual-mpnet-base-v2
  3. NLI cross-encoder model (cross-encoder/nli-MiniLM2-L6-H768)

Models 2 and 3 are cached by HuggingFace Hub in ~/.cache/huggingface/hub/
"""

from __future__ import annotations

import subprocess
import sys


def _header(msg: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {msg}")
    print('=' * 60)


def download_spacy_model(model_name: str = "es_core_news_lg") -> bool:
    _header(f"spaCy: {model_name}")
    # Check if already installed
    try:
        import spacy
        spacy.load(model_name, disable=["everything"])
        print(f"  [OK] Already installed: {model_name}")
        return True
    except OSError:
        pass

    print(f"  Downloading {model_name} via pip...")
    result = subprocess.run(
        [sys.executable, "-m", "spacy", "download", model_name],
        check=False,
    )
    if result.returncode != 0:
        print(f"  [FAIL] Could not download {model_name}")
        print("  Manual install: python -m spacy download es_core_news_lg")
        return False

    print(f"  [OK] {model_name} downloaded")
    return True


def download_sentence_transformer(
    model_name: str = "paraphrase-multilingual-mpnet-base-v2",
) -> bool:
    _header(f"Sentence-Transformers: {model_name}")
    try:
        from sentence_transformers import SentenceTransformer

        print(f"  Loading/downloading {model_name} ...")
        model = SentenceTransformer(model_name)
        _ = model.encode("prueba de carga")
        print(f"  [OK] {model_name} ready")
        return True
    except ImportError:
        print("  [FAIL] sentence-transformers not installed")
        print("  Run: pip install sentence-transformers")
        return False
    except Exception as exc:
        print(f"  [FAIL] {exc}")
        return False


def download_nli_model(
    model_name: str = "cross-encoder/nli-MiniLM2-L6-H768",
) -> bool:
    _header(f"NLI Model: {model_name}")
    try:
        from transformers import pipeline as hf_pipeline

        print(f"  Loading/downloading {model_name} ...")
        pipe = hf_pipeline("zero-shot-classification", model=model_name, device=-1)
        _ = pipe("prueba", candidate_labels=["entailment", "contradiction", "neutral"])
        print(f"  [OK] {model_name} ready")
        return True
    except ImportError:
        print("  [FAIL] transformers not installed")
        print("  Run: pip install transformers torch")
        return False
    except Exception as exc:
        print(f"  [FAIL] {exc}")
        return False


def main() -> None:
    print("Descargando modelos NLP...")

    results = {
        "spacy_es_core_news_lg": download_spacy_model(),
        "sentence_transformers": download_sentence_transformer(),
        "nli_model": download_nli_model(),
    }

    print("\n" + "=" * 60)
    print("  Resumen:")
    all_ok = True
    for name, ok in results.items():
        status = "[OK]  " if ok else "[FAIL]"
        print(f"    {status} {name}")
        if not ok:
            all_ok = False

    if all_ok:
        print("\n  Todos los modelos están listos.")
    else:
        print("\n  Algunos modelos no se descargaron. Revisa los errores.")
        sys.exit(1)


if __name__ == "__main__":
    main()
