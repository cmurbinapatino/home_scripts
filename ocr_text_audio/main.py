"""Bootstrap the OCR/audio project by checking config, dependencies, folders, and pipeline steps."""

from __future__ import annotations

# importlib permite validar si paquetes Python ya están instalados.
import importlib.util

# json se usa para leer config.json.
import json

# subprocess sirve para instalar paquetes faltantes con pip.
import subprocess

# sys da acceso al intérprete Python actual del venv.
import sys

# Path permite manejar rutas de forma segura.
from pathlib import Path


def project_root() -> Path:
    """
    Devuelve la carpeta donde está este archivo main.py.
    """
    return Path(__file__).resolve().parent


def config_path() -> Path:
    """
    Devuelve la ruta completa del archivo config.json.
    """
    return project_root() / "config.json"


def load_or_create_config() -> dict:
    """
    Lee config.json.

    Si no existe, muestra un error pidiendo crearlo.
    """
    path = config_path()

    if not path.exists():
        raise FileNotFoundError(
            f"No existe config.json en: {path}\n"
            "Por favor, crea el archivo config.json con la configuración necesaria."
        )

    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"config.json tiene formato JSON inválido: {e}")

    # Validaciones básicas
    if not config.get("directory"):
        raise ValueError("El campo 'directory' es obligatorio en config.json")

    print(f"[OK] config.json cargado: {path}")
    return config


def ensure_python_dependencies(packages: list[str]) -> list[str]:
    """
    Verifica e instala paquetes faltantes.

    Devuelve una lista de paquetes que no pudieron instalarse.
    """
    import_map = {
        "pillow": "PIL",
        "faster-whisper": "faster_whisper",
        "pytesseract": "pytesseract",
        "pypdfium2": "pypdfium2",
        # nuevos paquetes del pipeline OCR de alta precisión
        "pdf2image": "pdf2image",
        "opencv-python": "cv2",
        "numpy": "numpy",
        "pandas": "pandas",
        "openpyxl": "openpyxl",
    }

    failed_packages: list[str] = []

    for package in packages:
        module_name = import_map.get(package, package.replace("-", "_"))

        if importlib.util.find_spec(module_name) is not None:
            print(f"[OK] Paquete disponible: {package}")
            continue

        try:
            print(f"[INFO] Instalando paquete faltante: {package}")
            subprocess.check_call([sys.executable, "-m", "pip", "install", package])
            print(f"[OK] Instalado: {package}")
        except Exception:
            failed_packages.append(package)
            print(f"[ERROR] No se pudo instalar: {package}")

    return failed_packages


def verify_required_scripts() -> None:
    """
    Verifica que los scripts críticos existan en la carpeta del proyecto.
    """
    required = [
        "logger_setup.py",
        "video_to_audio.py",
        "batch_processor.py",
        "transcribe_audio.py",
        "ocr_image.py",
        # módulos del pipeline OCR de alta precisión (pdf2image + OpenCV + pytesseract)
        "pdf_to_images.py",
        "image_preprocess.py",
        "ocr_engine.py",
        "ocr_results.py",
    ]

    missing = [name for name in required if not (project_root() / name).exists()]

    if missing:
        raise FileNotFoundError(
            f"Faltan scripts requeridos en el proyecto: {', '.join(missing)}"
        )

    print("[OK] Scripts requeridos verificados.")


def main() -> None:
    """
    Flujo principal del proyecto.

    Orden:
    1. Configuración
    2. Dependencias
    3. Verificación de scripts
    4. Estructura de carpetas
    5. Logger
    6. Detección de Tesseract
    7. Conversión video -> audio
    8. Procesamiento audio + OCR
    """
    print("=== INICIO DEL PROYECTO OCR / AUDIO ===")
    print(f"[INFO] Carpeta del proyecto: {project_root()}")

    try:
        # Paso 1: config.
        config = load_or_create_config()

        # Paso 2: dependencias.
        failed_packages = ensure_python_dependencies(config.get("python_packages", []))

        # Paso 3: scripts obligatorios.
        verify_required_scripts()

        # Importación diferida para asegurar que las dependencias ya existan.
        from logger_setup import setup_logger
        from batch_processor import ensure_structure, run_batch
        from video_to_audio import process_videos

        # resolve_tesseract_cmd viene del nuevo motor OCR que usa el pipeline limpio
        from ocr_engine import resolve_tesseract_cmd

        # Paso 4: estructura de carpetas.
        base_dir = Path(config["directory"])
        base_dir.mkdir(parents=True, exist_ok=True)

        paths = ensure_structure(base_dir, config)
        print(f"[OK] Estructura verificada en: {paths['root']}")

        # Paso 5: logger.
        log_files_cfg = config.get("log_files", {})
        app_log = log_files_cfg.get("app_log", "app.log")
        logger = setup_logger(paths["logs"], app_log)
        logger.info("Inicio de bootstrap del proyecto.")
        print(f"[OK] Logger listo en: {paths['logs'] / app_log}")

        # Resultado de dependencias Python.
        if failed_packages:
            logger.warning(
                "No se pudieron instalar algunos paquetes Python: %s",
                ", ".join(failed_packages),
            )
            print(f"[WARN] Paquetes con fallo: {', '.join(failed_packages)}")
        else:
            logger.info("Dependencias Python verificadas correctamente.")
            print("[OK] Dependencias Python verificadas.")

        # Paso 6: detectar Tesseract.
        resolved_tesseract = resolve_tesseract_cmd(config.get("tesseract_cmd"))

        if resolved_tesseract:
            # Actualizamos solo en memoria; no sobreescribimos config.json.
            config["tesseract_cmd"] = resolved_tesseract
            logger.info("Tesseract detectado en: %s", resolved_tesseract)
            print(f"[OK] Tesseract detectado: {resolved_tesseract}")
        else:
            logger.warning("Tesseract no fue encontrado.")
            logger.warning("La transcripción de audio sí funcionará.")
            logger.warning("El OCR se omitirá hasta instalar/configurar Tesseract.")
            print("[WARN] Tesseract no fue encontrado. OCR será omitido.")

        # Paso 7: convertir videos a audio.
        try:
            print("[INFO] Ejecutando conversión de video a audio...")
            video_stats = process_videos(config=config, logger=logger)

            logger.info(
                "Resumen video_to_audio | total=%s | success=%s | skipped=%s | error=%s",
                video_stats["total"],
                video_stats["success"],
                video_stats["skipped"],
                video_stats["error"],
            )

            print(
                f"[OK] video_to_audio | total={video_stats['total']} | "
                f"success={video_stats['success']} | skipped={video_stats['skipped']} | error={video_stats['error']}"
            )

        except Exception as exc:
            logger.exception("Falló la fase video_to_audio.")
            print(f"[ERROR] Falló video_to_audio: {exc}")

        # Paso 8: procesar audio e imágenes.
        try:
            print("[INFO] Ejecutando procesamiento por lotes...")
            run_batch(config=config, logger=logger)
            print("[OK] batch_processor finalizado.")
        except Exception as exc:
            logger.exception("Falló la fase batch_processor.")
            print(f"[ERROR] Falló batch_processor: {exc}")

        logger.info("Bootstrap completado correctamente.")
        print("[OK] Proceso general finalizado.")

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
