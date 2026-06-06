"""Configure rotating file and console logging for the OCR/audio pipeline."""

from __future__ import annotations

# logging se usa para registrar eventos del sistema, errores y mensajes útiles.
import logging

# RotatingFileHandler permite que el log no crezca indefinidamente.
from logging.handlers import RotatingFileHandler

# Path facilita el manejo de carpetas y archivos.
from pathlib import Path


def setup_logger(log_dir: Path, log_filename: str = "app.log") -> logging.Logger:
    """
    Crea y configura un logger central para toda la aplicación.

    Qué hace:
    - Crea la carpeta de logs si no existe.
    - Escribe un archivo app.log con rotación automática.
    - También imprime mensajes en consola.
    - Evita duplicar handlers si se llama varias veces.
    """
    # Garantiza que la carpeta de logs exista antes de crear los archivos.
    log_dir.mkdir(parents=True, exist_ok=True)

    # Creamos un logger con nombre fijo para reutilizarlo en todo el proyecto.
    logger = logging.getLogger("ocr_audio_app")

    # Nivel general del logger: INFO para operación normal.
    logger.setLevel(logging.INFO)

    # Si el logger ya tenía handlers, no los duplicamos.
    if logger.handlers:
        return logger

    # Formato uniforme para consola y archivo.
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Handler para archivo con rotación.
    # maxBytes limita el tamaño del log.
    # backupCount conserva versiones antiguas.
    file_handler = RotatingFileHandler(
        log_dir / log_filename,
        maxBytes=2_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    # Handler para consola.
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # Registramos ambos handlers.
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    # Evita que el log se duplique por propagación al root logger.
    logger.propagate = False

    return logger
