from __future__ import annotations

# csv para el log tabular por archivo.
import csv

# json para cargar config.json.
import json

# shutil para mover archivos procesados.
import shutil
import time

# datetime para timestamps de auditoría.
from datetime import datetime

# Path para manejo robusto de rutas.
from pathlib import Path

# Tipado opcional y logger.
import logging
from typing import Optional

# Motor de transcripción de audio.
from transcribe_audio import transcribe_audio

# ocr_engine se importa de forma lazy dentro de process_image_files()
# para que un paquete faltante (pdf2image, opencv) no bloquee el arranque
# completo ni la transcripción de audio.


# Extensiones soportadas.
AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".m4a", ".webm", ".mp4", ".mpeg", ".mpga", ".ogg", ".flac", ".wma"
}

IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".pdf"
}


def load_config(config_path: str | None = None) -> dict:
    """
    Carga config.json y devuelve el diccionario de configuración.

    Si no se pasa config_path, busca config.json en la carpeta del script
    (no en el directorio de trabajo actual).
    """
    if config_path is None:
        config_file = Path(__file__).resolve().parent / "config.json"
    else:
        config_file = Path(config_path)

    if not config_file.exists():
        raise FileNotFoundError(f"No existe el archivo de configuración: {config_file}")

    with config_file.open("r", encoding="utf-8") as f:
        return json.load(f)


def ensure_structure(base_path: Path) -> dict[str, Path]:
    """
    Crea toda la estructura de carpetas necesaria para el proyecto.

    Incluye también:
    - input/video
    - processed/video
    aunque este batch no procese videos directamente.
    """
    root = base_path / "transcriptions"

    paths = {
        "root": root,
        "input_audio": root / "input" / "audio",
        "input_images": root / "input" / "images",
        "input_video": root / "input" / "video",
        "output_audio": root / "output" / "audio_txt",
        "output_images": root / "output" / "image_txt",
        "processed_audio": root / "processed" / "audio",
        "processed_images": root / "processed" / "images",
        "processed_video": root / "processed" / "video",
        "logs": root / "logs",
    }

    for folder in paths.values():
        folder.mkdir(parents=True, exist_ok=True)

    return paths


def get_sorted_files(
    folder: Path,
    allowed_extensions: set[str],
    sort_mode: str = "alphabetical",
) -> list[Path]:
    """
    Devuelve archivos válidos ordenados.

    sort_mode actual:
    - alphabetical
    """
    files = [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in allowed_extensions
    ]

    return sorted(files, key=lambda p: p.name.lower())


def write_text_file(output_file: Path, content: str) -> None:
    """
    Guarda el texto de salida en UTF-8.
    """
    output_file.write_text(content, encoding="utf-8")


def append_process_log(
    log_file: Path,
    file_type: str,
    source_file: Path,
    output_file: Path,
    status: str,
    message: str,
) -> None:
    """
    Agrega una línea al CSV de auditoría por archivo procesado.
    """
    file_exists = log_file.exists()

    with log_file.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if not file_exists:
            writer.writerow(
                ["timestamp", "type", "source_file", "output_file", "status", "message"]
            )

        writer.writerow(
            [
                datetime.now().isoformat(),
                file_type,
                str(source_file),
                str(output_file),
                status,
                message,
            ]
        )


def safe_move_file(source_file: Path, target_folder: Path) -> Path:
    """
    Mueve un archivo a una carpeta de destino sin sobrescribir nombres existentes.
    """
    target_folder.mkdir(parents=True, exist_ok=True)

    destination = target_folder / source_file.name

    if not destination.exists():
        shutil.move(str(source_file), str(destination))
        return destination

    counter = 1
    while True:
        candidate = target_folder / f"{source_file.stem}_{counter}{source_file.suffix}"
        if not candidate.exists():
            shutil.move(str(source_file), str(candidate))
            return candidate
        counter += 1


def process_audio_files(
    paths: dict[str, Path],
    config: dict,
    logger: Optional[logging.Logger] = None,
) -> dict[str, int]:
    """
    Procesa todos los archivos de audio en input/audio.

    Si un archivo falla:
    - registra error
    - continúa con el siguiente
    """
    process_cfg = config.get("processing", {})
    sort_mode = process_cfg.get("sort_mode", "alphabetical")
    model_size = process_cfg.get("audio_model_size", "small")
    language = process_cfg.get("audio_language", "es")
    device = process_cfg.get("audio_device", "cpu")
    compute_type = process_cfg.get("audio_compute_type", "int8")
    chunk_seconds = int(process_cfg.get("audio_chunk_seconds", 300))
    vad_filter = bool(process_cfg.get("audio_vad_filter", True))

    files = get_sorted_files(paths["input_audio"], AUDIO_EXTENSIONS, sort_mode=sort_mode)
    log_file = paths["logs"] / "process_log.csv"

    stats = {"success": 0, "error": 0, "skipped": 0, "total": len(files)}

    if not files:
        if logger:
            logger.info("No hay audios para procesar.")
        return stats

    if logger:
        logger.info("Audios encontrados: %s", len(files))

    for index, file_path in enumerate(files, start=1):
        output_file = paths["output_audio"] / f"{file_path.stem}.txt"

        try:
            if logger:
                logger.info("[AUDIO %s/%s] Procesando %s", index, len(files), file_path.name)

            # Si ya existe el .txt, se omite reproceso y se mueve el original.
            if output_file.exists():
                safe_move_file(file_path, paths["processed_audio"])

                append_process_log(
                    log_file=log_file,
                    file_type="audio",
                    source_file=file_path,
                    output_file=output_file,
                    status="skipped",
                    message="Ya existía salida .txt; archivo movido a processed.",
                )

                stats["skipped"] += 1

                if logger:
                    logger.info("Audio omitido porque ya existía salida: %s", file_path.name)

                continue

            result = transcribe_audio(
                file_path=file_path,
                model_size=model_size,
                language=language,
                device=device,
                compute_type=compute_type,
                chunk_seconds=chunk_seconds,
                vad_filter=vad_filter,
                logger=logger,
            )

            write_text_file(output_file, result)
            safe_move_file(file_path, paths["processed_audio"])

            append_process_log(
                log_file=log_file,
                file_type="audio",
                source_file=file_path,
                output_file=output_file,
                status="success",
                message="Transcripción completada.",
            )

            stats["success"] += 1

        except Exception as exc:
            append_process_log(
                log_file=log_file,
                file_type="audio",
                source_file=file_path,
                output_file=output_file,
                status="error",
                message=str(exc),
            )

            stats["error"] += 1

            if logger:
                logger.exception("Error procesando audio: %s", file_path.name)

    return stats


def process_image_files(
    paths: dict[str, Path],
    config: dict,
    logger: Optional[logging.Logger] = None,
) -> dict[str, int]:
    """
    Procesa todas las imágenes en input/images.

    Si Tesseract no está disponible:
    - marca todas como skipped
    - no rompe el proceso general
    """
    # Import lazy: evita que un paquete faltante (pdf2image, cv2) bloquee
    # el arranque completo. Solo falla si realmente hay imágenes que procesar.
    from ocr_engine import (
        extract_text_from_image_clean,
        extract_text_from_pdf_clean,
        resolve_tesseract_cmd,
    )

    process_cfg = config.get("processing", {})
    sort_mode               = process_cfg.get("sort_mode", "alphabetical")
    ocr_languages           = process_cfg.get("ocr_languages", "spa+eng")
    configured_tesseract_cmd = config.get("tesseract_cmd")

    # Parámetros del pipeline de limpieza OpenCV
    pdf_dpi           = int(process_cfg.get("pdf_dpi", 300))
    denoise_strength  = int(process_cfg.get("denoise_strength", 10))
    binarize_method   = process_cfg.get("binarize_method", "otsu")
    apply_deskew      = bool(process_cfg.get("apply_deskew", True))
    apply_morphology  = bool(process_cfg.get("apply_morphology", True))
    ocr_psm           = int(process_cfg.get("ocr_psm", 3))
    ocr_oem           = int(process_cfg.get("ocr_oem", 3))

    files = get_sorted_files(paths["input_images"], IMAGE_EXTENSIONS, sort_mode=sort_mode)
    log_file = paths["logs"] / "process_log.csv"

    stats = {"success": 0, "error": 0, "skipped": 0, "total": len(files)}

    if not files:
        if logger:
            logger.info("No hay imágenes para procesar.")
        return stats

    resolved_tesseract_cmd = resolve_tesseract_cmd(configured_tesseract_cmd)

    if not resolved_tesseract_cmd:
        message = (
            "Tesseract no está disponible. "
            "Las imágenes permanecen en input/images y serán procesadas cuando Tesseract esté instalado."
        )

        for file_path in files:
            output_file = paths["output_images"] / f"{file_path.stem}.txt"
            append_process_log(
                log_file=log_file,
                file_type="image",
                source_file=file_path,
                output_file=output_file,
                status="pending_tesseract",
                message=message,
            )
            stats["skipped"] += 1

        if logger:
            logger.warning(message)

        return stats

    if logger:
        logger.info("Imágenes encontradas: %s", len(files))

    for index, file_path in enumerate(files, start=1):
        output_file = paths["output_images"] / f"{file_path.stem}.txt"

        try:
            if logger:
                logger.info("[IMAGE %s/%s] Procesando %s", index, len(files), file_path.name)

            if output_file.exists():
                safe_move_file(file_path, paths["processed_images"])

                append_process_log(
                    log_file=log_file,
                    file_type="image",
                    source_file=file_path,
                    output_file=output_file,
                    status="skipped",
                    message="Ya existía salida .txt; archivo movido a processed.",
                )

                stats["skipped"] += 1

                if logger:
                    logger.info("Imagen omitida porque ya existía salida: %s", file_path.name)

                continue

            # Enrutar según tipo: PDF usa pdf2image + OpenCV por página;
            # imagen usa Pillow + OpenCV directo.
            if file_path.suffix.lower() == ".pdf":
                result = extract_text_from_pdf_clean(
                    file_path=file_path,
                    languages=ocr_languages,
                    tesseract_cmd=resolved_tesseract_cmd,
                    dpi=pdf_dpi,
                    denoise_strength=denoise_strength,
                    binarize_method=binarize_method,
                    apply_deskew=apply_deskew,
                    apply_morphology=apply_morphology,
                    psm=ocr_psm,
                    oem=ocr_oem,
                    logger=logger,
                )
            else:
                result = extract_text_from_image_clean(
                    file_path=file_path,
                    languages=ocr_languages,
                    tesseract_cmd=resolved_tesseract_cmd,
                    denoise_strength=denoise_strength,
                    binarize_method=binarize_method,
                    apply_deskew=apply_deskew,
                    apply_morphology=apply_morphology,
                    psm=ocr_psm,
                    oem=ocr_oem,
                    logger=logger,
                )

            write_text_file(output_file, result)
            time.sleep(2)
            safe_move_file(file_path, paths["processed_images"])

            append_process_log(
                log_file=log_file,
                file_type="image",
                source_file=file_path,
                output_file=output_file,
                status="success",
                message="OCR completado con preprocesamiento OpenCV.",
            )

            stats["success"] += 1

        except Exception as exc:
            append_process_log(
                log_file=log_file,
                file_type="image",
                source_file=file_path,
                output_file=output_file,
                status="error",
                message=str(exc),
            )

            stats["error"] += 1

            if logger:
                logger.exception("Error procesando imagen: %s", file_path.name)

    return stats


def run_batch(config: dict, logger: Optional[logging.Logger] = None) -> None:
    """
    Ejecuta el batch completo:
    - audio
    - imágenes

    No procesa videos directamente, porque esa fase ya corre antes
    desde main.py con video_to_audio.py.
    """
    base_path = Path(config["directory"])
    paths = ensure_structure(base_path)

    if logger:
        logger.info("Carpeta base: %s", base_path)
        logger.info("Raíz de trabajo: %s", paths["root"])
        logger.info("Inicio de procesamiento.")

    audio_stats = process_audio_files(paths=paths, config=config, logger=logger)
    image_stats = process_image_files(paths=paths, config=config, logger=logger)

    if logger:
        logger.info(
            "Resumen audio | total=%s | success=%s | error=%s | skipped=%s",
            audio_stats["total"],
            audio_stats["success"],
            audio_stats["error"],
            audio_stats["skipped"],
        )
        logger.info(
            "Resumen imagen | total=%s | success=%s | error=%s | skipped=%s",
            image_stats["total"],
            image_stats["success"],
            image_stats["error"],
            image_stats["skipped"],
        )
        logger.info("Proceso finalizado.")


if __name__ == "__main__":
    from logger_setup import setup_logger

    try:
        config = load_config()
        base_path = Path(config["directory"])
        paths = ensure_structure(base_path)
        logger = setup_logger(paths["logs"])

        run_batch(config=config, logger=logger)
        print("[OK] batch_processor finalizado.")
    except Exception as exc:
        print(f"[ERROR] {exc}")