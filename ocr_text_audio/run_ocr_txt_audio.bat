@echo off

:: Si no fue lanzado desde una ventana CMD interactiva, relanzar con cmd /k
if "%~1" NEQ "_launched" (
    start "OCR / Audio Processor" cmd /k "%~f0" _launched
    exit /b 0
)

setlocal EnableDelayedExpansion
chcp 65001 >nul 2>&1
title OCR / Audio Processor

:: ── Locate project root (same folder as this .bat) ──────────────────────────
set "PROJECT_DIR=%~dp0"
set "PROJECT_DIR=%PROJECT_DIR:~0,-1%"
set "MAIN_PY=%PROJECT_DIR%\main.py"

:: ── Detect Python (venv first, then system) ──────────────────────────────────
set "VENV_PY=%PROJECT_DIR%\.venv\Scripts\python.exe"
if exist "%VENV_PY%" (
    set "PYTHON=%VENV_PY%"
) else (
    where python >nul 2>&1
    if !ERRORLEVEL! equ 0 (
        set "PYTHON=python"
    ) else (
        where py >nul 2>&1
        if !ERRORLEVEL! equ 0 (
            set "PYTHON=py"
        ) else (
            echo.
            echo  [ERROR] Python no encontrado en el PATH.
            echo  Instala Python o activa el entorno virtual.
            echo.
            pause
            exit /b 1
        )
    )
)

:: ── Verify main.py exists ─────────────────────────────────────────────────────
if not exist "%MAIN_PY%" (
    echo.
    echo  [ERROR] No se encontro main.py en: %MAIN_PY%
    echo.
    pause
    exit /b 1
)

:MENU
cls
echo.
echo  +----------------------------------------------+
echo  ^|       OCR / Audio Processor  ^|  v1.0         ^|
echo  +----------------------------------------------+
echo  ^|  Proyecto : %PROJECT_DIR%
echo  ^|  Python   : %PYTHON%
echo  +----------------------------------------------+
echo  ^|                                              ^|
echo  ^|   [1]  Ejecutar proceso completo             ^|
echo  ^|   [2]  Solo verificar dependencias           ^|
echo  ^|   [3]  Abrir carpeta del proyecto            ^|
echo  ^|   [4]  Ver config.json                       ^|
echo  ^|   [Q]  Salir                                 ^|
echo  ^|                                              ^|
echo  +----------------------------------------------+
echo.
set /p "CHOICE=  Selecciona una opcion: "

if /i "!CHOICE!"=="1" goto RUN_FULL
if /i "!CHOICE!"=="2" goto CHECK_DEPS
if /i "!CHOICE!"=="3" goto OPEN_FOLDER
if /i "!CHOICE!"=="4" goto VIEW_CONFIG
if /i "!CHOICE!"=="Q" goto EXIT
goto MENU

:: ── [1] Full run ─────────────────────────────────────────────────────────────
:RUN_FULL
cls
echo.
echo  [INFO] Iniciando proceso completo...
echo  [INFO] Presiona Ctrl+C para detener en cualquier momento.
echo  ---------------------------------------------------------
echo.
"%PYTHON%" "%MAIN_PY%"
set "EXIT_CODE=!ERRORLEVEL!"
echo.
echo  ---------------------------------------------------------
if !EXIT_CODE! equ 0 (
    echo  [OK] Proceso finalizado correctamente.  Codigo: !EXIT_CODE!
) else (
    echo  [ERROR] Proceso termino con codigo: !EXIT_CODE!
)
echo.
pause
goto MENU

:: ── [2] Dependency check only ─────────────────────────────────────────────────
:CHECK_DEPS
cls
echo.
echo  [INFO] Verificando dependencias Python...
echo  ---------------------------------------------------------
echo.
"%PYTHON%" -c "
import json, importlib.util, sys
from pathlib import Path
cfg = json.loads(Path(r'%PROJECT_DIR%\config.json').read_text(encoding='utf-8'))
import_map = {
    'pillow':'PIL','faster-whisper':'faster_whisper',
    'pytesseract':'pytesseract','pypdfium2':'pypdfium2',
    'pdf2image':'pdf2image','opencv-python':'cv2',
    'numpy':'numpy','pandas':'pandas','openpyxl':'openpyxl',
}
ok, missing = [], []
for pkg in cfg.get('python_packages', []):
    mod = import_map.get(pkg, pkg.replace('-','_'))
    (ok if importlib.util.find_spec(mod) else missing).append(pkg)
print('[OK]     ', ', '.join(ok) if ok else '(ninguno)')
print('[FALTA]  ', ', '.join(missing) if missing else '(ninguno)')
"
echo.
pause
goto MENU

:: ── [3] Open folder ───────────────────────────────────────────────────────────
:OPEN_FOLDER
explorer "%PROJECT_DIR%"
goto MENU

:: ── [4] View config ───────────────────────────────────────────────────────────
:VIEW_CONFIG
cls
echo.
echo  -- config.json --------------------------------------------
echo.
type "%PROJECT_DIR%\config.json"
echo.
echo  -----------------------------------------------------------
echo.
pause
goto MENU

:: ── [Q] Exit ─────────────────────────────────────────────────────────────────
:EXIT
cls
echo.
echo  Hasta luego.
echo.
endlocal
exit /b 0
