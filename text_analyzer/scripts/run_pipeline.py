"""
Convenience wrapper to run the full pipeline from the project root.

Usage:
    python scripts/run_pipeline.py --expediente EXP001
    python scripts/run_pipeline.py --expediente EXP001 --input-dir ./data/input --no-nli

This script adjusts sys.path so src/ is importable without installing the package.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure project root is on sys.path
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(description="Ejecutar pipeline completo de análisis documental")
    parser.add_argument("--expediente", default="EXP001", help="ID del expediente (usado en nombres de archivos)")
    parser.add_argument("--input-dir", default=None, help="Directorio de entrada (default: data/input)")
    parser.add_argument("--ocr", action="store_true", help="Activar OCR (desactivado por defecto)")
    parser.add_argument("--no-nli", action="store_true", help="Omitir NLI en comparación de documentos")
    args = parser.parse_args()

    from src.cli.main import cmd_pipeline

    class PipelineArgs:
        expediente = args.expediente
        input_dir = args.input_dir
        ocr = args.ocr
        no_nli = args.no_nli

    sys.exit(cmd_pipeline(PipelineArgs()))


if __name__ == "__main__":
    main()
