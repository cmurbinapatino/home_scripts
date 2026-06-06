#!/usr/bin/env bash
# ────────────────────────────────────────────────────────────────────────────
# setup_env.sh — Create .venv and install all dependencies (Linux / macOS)
# ────────────────────────────────────────────────────────────────────────────
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

echo "=== Creando entorno virtual .venv ==="
python3 -m venv .venv

echo "=== Activando .venv ==="
# shellcheck disable=SC1091
source .venv/bin/activate

echo "=== Actualizando pip/setuptools/wheel ==="
pip install --upgrade pip setuptools wheel

echo "=== Instalando torch (CPU) ==="
# Remove --index-url for GPU builds; use the CUDA-specific wheel URL instead.
pip install torch --index-url https://download.pytorch.org/whl/cpu

echo "=== Instalando dependencias ==="
pip install -r requirements.txt

echo "=== Descargando modelos NLP ==="
python scripts/download_models.py

echo ""
echo "=== Setup completo ==="
echo "Para activar el entorno:"
echo "    source .venv/bin/activate"
echo ""
echo "Para ejecutar el pipeline:"
echo "    python scripts/run_pipeline.py --expediente EXP001"
