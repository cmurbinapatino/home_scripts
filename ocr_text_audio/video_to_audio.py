from __future__ import annotations

# csv: registrar resultado por video
import csv

# shutil: mover videos ya procesados
import shutil

# wave: escribir WAV estándar
import wave

# datetime: timestamp en logs CSV
from datetime import datetime

# Path: manejo robusto de rutas
from pathlib import Path

# typing: tipado opcional y logger
import logging
from typing import Optional

# av: abrir video y extraer audio en streaming
import av

# numpy: convertir buffers de audio a PCM int16
import numpy as np

# Logger central del proyecto
from logger_setup import setup_logger

# load_config se reutiliza desde batch_processor para no duplicar lógica.
from batch_processor import load_config


# Extensiones de video soportadas para extracción de audio.
VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".m4v", ".mpeg", ".mpg"
}

# Formato objetivo del audio de salida.
DEFAULT_SAMPLE_RATE = 16000
DEFAULT_CHANNELS = 1
DEFAULT_SAMPLE_WIDTH_BYTES = 2  # int16 = 2 bytes


def ensure_structure(base_path: Path) -> dict[str, Path]:
    """
    Crea la estructura mínima necesaria para este proceso si aún no existe.

    Importante:
    - input/video: videos de entrada
    - input/audio: audios convertidos
    - processed/video: videos ya convertidos
    - logs: logs técnicos y CSV
    """
    root = base_path / "transcriptions"

    paths = {
        "root": root,
        "input_audio": root / "input" / "audio",
        "input_video": root / "input" / "video",
        "logs": root / "logs",
        "processed_video": root / "processed" / "video",
    }

    for folder in paths.values():
        folder.mkdir(parents=True, exist_ok=True)

    return paths


def get_sorted_video_files(folder: Path) -> list[Path]:
    """
    Devuelve los videos válidos en orden alfabético.
    """
    files = [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    ]
    return sorted(files, key=lambda p: p.name.lower())


def append_csv_log(
    log_file: Path,
    source_file: Path,
    output_file: Path,
    status: str,
    message: str,
) -> None:
    """
    Escribe una fila en el CSV de control del proceso.

    Se usa para auditoría rápida:
    - success
    - skipped
    - error
    """
    file_exists = log_file.exists()

    with log_file.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if not file_exists:
            writer.writerow(
                ["timestamp", "source_file", "output_file", "status", "message"]
            )

        writer.writerow(
            [
                datetime.now().isoformat(),
                str(source_file),
                str(output_file),
                status,
                message,
            ]
        )


def safe_move_file(source_file: Path, target_folder: Path) -> Path:
    """
    Mueve un archivo evitando sobrescritura.

    Si ya existe un archivo con el mismo nombre, crea uno con sufijo _1, _2, etc.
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


def unique_output_audio_path(output_folder: Path, source_video: Path, extension: str) -> Path:
    """
    Genera una ruta de salida segura para el audio convertido.

    Ejemplo:
    - video.mp4 -> video.wav
    - si ya existe -> video_1.wav
    """
    extension = extension.lower().lstrip(".")
    output_path = output_folder / f"{source_video.stem}.{extension}"

    if not output_path.exists():
        return output_path

    counter = 1
    while True:
        candidate = output_folder / f"{source_video.stem}_{counter}.{extension}"
        if not candidate.exists():
            return candidate
        counter += 1


def extract_audio_to_wav(
    input_video: Path,
    output_wav: Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    channels: int = DEFAULT_CHANNELS,
    logger: Optional[logging.Logger] = None,
) -> None:
    """
    Extrae el audio de un video y lo guarda como WAV mono 16kHz.

    Diseño:
    - trabaja en streaming
    - no carga el video completo en RAM
    - re-muestrea a formato estable para transcripción posterior
    """
    if channels != 1:
        raise ValueError("Este script actualmente solo soporta salida mono (1 canal).")

    # Abrimos el contenedor multimedia.
    container = av.open(str(input_video))

    try:
        # Buscamos pista de audio.
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise RuntimeError(f"No se encontró pista de audio en: {input_video.name}")

        audio_stream = audio_streams[0]

        # Convertimos todo a formato Whisper-friendly:
        # - s16 = 16-bit signed integer
        # - mono
        # - 16 kHz
        resampler = av.audio.resampler.AudioResampler(
            format="s16",
            layout="mono",
            rate=sample_rate,
        )

        # Abrimos archivo WAV de salida.
        with wave.open(str(output_wav), "wb") as wav_file:
            wav_file.setnchannels(channels)
            wav_file.setsampwidth(DEFAULT_SAMPLE_WIDTH_BYTES)
            wav_file.setframerate(sample_rate)

            # Decodificamos frame a frame para no saturar memoria.
            for frame in container.decode(audio_stream):
                resampled_frames = resampler.resample(frame)

                # Dependiendo de PyAV, puede devolver un frame o una lista.
                if not isinstance(resampled_frames, list):
                    resampled_frames = [resampled_frames]

                for resampled_frame in resampled_frames:
                    if resampled_frame is None:
                        continue

                    # Convertimos a ndarray y luego a bytes PCM int16.
                    array = resampled_frame.to_ndarray()
                    pcm_bytes = array.T.astype(np.int16).tobytes()
                    wav_file.writeframes(pcm_bytes)

        if logger:
            logger.info(
                "Video convertido a audio correctamente | video=%s | salida=%s",
                input_video.name,
                output_wav.name,
            )

    finally:
        # Cerramos siempre el contenedor, incluso si hubo error.
        container.close()


def process_videos(config: dict, logger: Optional[logging.Logger] = None) -> dict[str, int]:
    """
    Procesa todos los videos de input/video.

    Flujo:
    1. lee videos
    2. convierte a WAV
    3. guarda WAV en input/audio
    4. mueve video a processed/video
    5. sigue con el siguiente aunque uno falle
    """
    base_path = Path(config["directory"])
    paths = ensure_structure(base_path)

    video_cfg = config.get("video_processing", {})
    enabled = video_cfg.get("enabled", True)
    move_processed_video = video_cfg.get("move_processed_video", True)
    output_audio_format = video_cfg.get("output_audio_format", "wav").lower()
    output_audio_sample_rate = int(video_cfg.get("output_audio_sample_rate", 16000))
    output_audio_channels = int(video_cfg.get("output_audio_channels", 1))

    if output_audio_format != "wav":
        raise ValueError("Este script actualmente solo genera WAV como salida.")

    csv_log_file = paths["logs"] / "video_to_audio_log.csv"
    video_files = get_sorted_video_files(paths["input_video"])

    stats = {"total": len(video_files), "success": 0, "skipped": 0, "error": 0}

    if not enabled:
        if logger:
            logger.warning("video_processing.enabled=false. Conversión de video deshabilitada.")
        return stats

    if not video_files:
        if logger:
            logger.info("No hay videos para convertir en input/video.")
        return stats

    if logger:
        logger.info("Videos encontrados para conversión: %s", len(video_files))

    for index, video_file in enumerate(video_files, start=1):
        try:
            if logger:
                logger.info("[VIDEO %s/%s] Procesando %s", index, len(video_files), video_file.name)

            # Ruta de salida del audio normalizado en input/audio.
            output_audio_file = unique_output_audio_path(
                output_folder=paths["input_audio"],
                source_video=video_file,
                extension=output_audio_format,
            )

            # Si ya existe un WAV base exacto y además el video sigue en input/video,
            # igual convertimos con nombre alternativo para no perder trazabilidad.
            extract_audio_to_wav(
                input_video=video_file,
                output_wav=output_audio_file,
                sample_rate=output_audio_sample_rate,
                channels=output_audio_channels,
                logger=logger,
            )

            # Mover el video original a processed/video si así está configurado.
            if move_processed_video:
                moved_to = safe_move_file(video_file, paths["processed_video"])
                move_message = f"Video movido a {moved_to}"
            else:
                move_message = "Video conservado en input/video"

            append_csv_log(
                log_file=csv_log_file,
                source_file=video_file,
                output_file=output_audio_file,
                status="success",
                message=f"Conversión completada. {move_message}",
            )

            stats["success"] += 1

        except Exception as exc:
            # Muy importante: si un video falla, se registra y se sigue con el siguiente.
            append_csv_log(
                log_file=csv_log_file,
                source_file=video_file,
                output_file=paths["input_audio"] / f"{video_file.stem}.wav",
                status="error",
                message=str(exc),
            )

            stats["error"] += 1

            if logger:
                logger.exception("Error convirtiendo video a audio | video=%s", video_file.name)

    return stats


def main() -> None:
    """
    Punto de entrada del script.

    Se ejecuta de forma independiente:
    - crea carpetas si faltan
    - inicializa logger
    - convierte videos a audio
    """
    try:
        config = load_config()

        base_path = Path(config["directory"])
        base_path.mkdir(parents=True, exist_ok=True)

        paths = ensure_structure(base_path)
        logger = setup_logger(paths["logs"])

        logger.info("Inicio de video_to_audio.py")

        stats = process_videos(config=config, logger=logger)

        logger.info(
            "Resumen video_to_audio | total=%s | success=%s | skipped=%s | error=%s",
            stats["total"],
            stats["success"],
            stats["skipped"],
            stats["error"],
        )

        print(
            f"[OK] video_to_audio finalizado | total={stats['total']} | "
            f"success={stats['success']} | error={stats['error']}"
        )

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()