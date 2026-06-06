# ────────────────────────────────────────────────────────────────────────────
# setup_env.ps1 — Create .venv and install all dependencies (Windows PowerShell)
# ────────────────────────────────────────────────────────────────────────────
# Run from the project root:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
#   .\scripts\setup_env.ps1
# ────────────────────────────────────────────────────────────────────────────

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== Creando entorno virtual .venv ===" -ForegroundColor Cyan
python -m venv .venv

Write-Host "=== Activando .venv ===" -ForegroundColor Cyan
& .\.venv\Scripts\Activate.ps1

Write-Host "=== Actualizando pip/setuptools/wheel ===" -ForegroundColor Cyan
pip install --upgrade pip setuptools wheel

Write-Host "=== Instalando torch (CPU) ===" -ForegroundColor Cyan
# For CUDA support, replace the index URL with the appropriate CUDA wheel URL.
# See: https://pytorch.org/get-started/locally/
pip install torch --index-url https://download.pytorch.org/whl/cpu

Write-Host "=== Instalando dependencias ===" -ForegroundColor Cyan
pip install -r requirements.txt

Write-Host "=== Descargando modelos NLP ===" -ForegroundColor Cyan
python scripts\download_models.py

Write-Host ""
Write-Host "=== Setup completo ===" -ForegroundColor Green
Write-Host "Para activar el entorno en una nueva terminal:"
Write-Host "    .\.venv\Scripts\Activate.ps1"
Write-Host ""
Write-Host "Para ejecutar el pipeline:"
Write-Host "    python scripts\run_pipeline.py --expediente EXP001"
