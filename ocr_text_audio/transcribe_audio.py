"""Transcribe audio files with faster-whisper using chunked decoding."""

from __future__ import annotations

# io se usa para construir archivos WAV en memoria si hiciera falta.
import io

# tempfile crea carpetas/archivos temporales seguros.
import tempfile

# wave escribe los segmentos de audio en formato WAV estándar.
import wave

# Path para validar y manejar rutas.
from pathlib import Path

# Tipado opcional y logger.
import logging
from typing import Generator, Optional

# av permite abrir y decodificar audio/video en streaming.
import av

# numpy para manejar buffers PCM.
import numpy as np

# motor local de transcripción.
from faster_whisper import WhisperModel


# Extensiones soportadas para entrada de audio/video.
AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".m4a", ".aac", ".webm", ".mp4", ".mpeg", ".mpga", ".ogg", ".flac", ".wma"
}

# Caché global de modelos Whisper para no recargar el modelo por cada archivo.
_MODEL_CACHE: dict[tuple[str, str, str], WhisperModel] = {}

# Parámetros estándar de audio para Whisper.
TARGET_SAMPLE_RATE = 16000
TARGET_CHANNELS = 1
SAMPLE_WIDTH_BYTES = 2  # int16 = 2 bytes


def validate_audio_file(file_path: str | Path) -> Path:
    """
    Valida que el archivo exista, sea archivo real y tenga una extensión soportada.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    if not path.is_file():
        raise ValueError(f"La ruta no corresponde a un archivo válido: {path}")

    if path.suffix.lower() not in AUDIO_EXTENSIONS:
        raise ValueError(f"Formato no soportado: {path.suffix}")

    return path


def get_whisper_model(
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
) -> WhisperModel:
    """
    Devuelve un modelo Whisper desde caché para reutilizarlo en múltiples archivos.
    """
    cache_key = (model_size, device, compute_type)

    if cache_key not in _MODEL_CACHE:
        _MODEL_CACHE[cache_key] = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
        )

    return _MODEL_CACHE[cache_key]


def _pcm_bytes_per_second() -> int:
    """
    Calcula cuántos bytes ocupa 1 segundo de audio PCM mono 16-bit a 16 kHz.
    """
    return TARGET_SAMPLE_RATE * TARGET_CHANNELS * SAMPLE_WIDTH_BYTES


def stream_audio_chunks_to_wav(
    input_file: str | Path,
    chunk_seconds: int = 600,
    logger: Optional[logging.Logger] = None,
) -> Generator[tuple[Path, float], None, None]:
    """
    Lee un archivo de audio/video en streaming y lo divide en archivos WAV pequeños.

    Devuelve:
    - la ruta temporal del chunk WAV
    - el segundo de inicio aproximado dentro del archivo original

    Esto evita cargar el archivo completo en RAM.
    """
    input_path = validate_audio_file(input_file)

    # Creamos una carpeta temporal para guardar los chunks WAV.
    with tempfile.TemporaryDirectory(prefix="fw_chunks_") as temp_dir:
        temp_dir_path = Path(temp_dir)

        # Abrimos el contenedor multimedia.
        container = av.open(str(input_path))

        # Buscamos el primer stream de audio.
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise RuntimeError(f"No se encontró pista de audio en: {input_path}")

        audio_stream = audio_streams[0]

        # Resampler para convertir todo a:
        # mono, 16-bit signed integer, 16kHz.
        resampler = av.audio.resampler.AudioResampler(
            format="s16",
            layout="mono",
            rate=TARGET_SAMPLE_RATE,
        )

        bytes_per_second = _pcm_bytes_per_second()
        max_chunk_bytes = chunk_seconds * bytes_per_second

        pcm_buffer = bytearray()
        chunk_index = 0
        chunk_start_seconds = 0.0

        # Recorremos los frames de audio en streaming.
        for frame in container.decode(audio_stream):
            # Re-muestreo del frame al formato objetivo.
            resampled_frames = resampler.resample(frame)

            # Dependiendo de PyAV, puede devolver uno o varios frames.
            if not isinstance(resampled_frames, list):
                resampled_frames = [resampled_frames]

            for resampled_frame in resampled_frames:
                if resampled_frame is None:
                    continue

                # Convertimos el frame a numpy y luego a bytes PCM.
                array = resampled_frame.to_ndarray()

                # Para mono suele venir como (1, n_samples).
                # Lo transponemos para una salida lineal consistente.
                pcm_bytes = array.T.astype(np.int16).tobytes()
                pcm_buffer.extend(pcm_bytes)

                # Cuando alcanzamos el tamaño de chunk, lo escribimos a WAV.
                while len(pcm_buffer) >= max_chunk_bytes:
                    chunk_data = bytes(pcm_buffer[:max_chunk_bytes])
                    del pcm_buffer[:max_chunk_bytes]

                    chunk_index += 1
                    chunk_file = temp_dir_path / f"chunk_{chunk_index:04d}.wav"
                    _write_wav_file(chunk_file, chunk_data)

                    if logger:
                        logger.info(
                            "Chunk generado | archivo=%s | chunk=%s | inicio_seg=%.2f | duracion_seg=%s",
                            input_path.name,
                            chunk_file.name,
                            chunk_start_seconds,
                            chunk_seconds,
                        )

                    yield chunk_file, chunk_start_seconds
                    # Eliminamos el chunk inmediatamente después de que el llamador lo procesó.
                    chunk_file.unlink(missing_ok=True)
                    chunk_start_seconds += chunk_seconds

        # Si quedaron datos al final, escribimos el último chunk parcial.
        if pcm_buffer:
            chunk_index += 1
            chunk_file = temp_dir_path / f"chunk_{chunk_index:04d}.wav"
            _write_wav_file(chunk_file, bytes(pcm_buffer))

            approx_duration = len(pcm_buffer) / bytes_per_second

            if logger:
                logger.info(
                    "Chunk final generado | archivo=%s | chunk=%s | inicio_seg=%.2f | duracion_aprox_seg=%.2f",
                    input_path.name,
                    chunk_file.name,
                    chunk_start_seconds,
                    approx_duration,
                )

            yield chunk_file, chunk_start_seconds
            # Eliminamos el chunk final inmediatamente después de que el llamador lo procesó.
            chunk_file.unlink(missing_ok=True)

        # Cerramos el contenedor explícitamente.
        container.close()


def _write_wav_file(output_path: Path, pcm_data: bytes) -> None:
    """
    Escribe datos PCM crudos como archivo WAV mono 16kHz / 16-bit.
    """
    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(TARGET_CHANNELS)
        wav_file.setsampwidth(SAMPLE_WIDTH_BYTES)
        wav_file.setframerate(TARGET_SAMPLE_RATE)
        wav_file.writeframes(pcm_data)


def transcribe_audio(
    file_path: str | Path,
    model_size: str = "small",
    language: str = "es",
    device: str = "cpu",
    compute_type: str = "int8",
    chunk_seconds: int = 600,
    vad_filter: bool = True,
    logger: Optional[logging.Logger] = None,
) -> str:
    """
    Transcribe un archivo largo por bloques, evitando cargar todo el audio en memoria.

    chunk_seconds:
    - 600 = 10 minutos por bloque
    - 300 = 5 minutos por bloque si tu PC va justa de RAM
    """
    audio_path = validate_audio_file(file_path)

    try:
        model = get_whisper_model(
            model_size=model_size,
            device=device,
            compute_type=compute_type,
        )

        full_text_parts: list[str] = []
        processed_chunks = 0
        failed_chunks = 0

        for chunk_file, chunk_start_seconds in stream_audio_chunks_to_wav(
            input_file=audio_path,
            chunk_seconds=chunk_seconds,
            logger=logger,
        ):
            try:
                segments, info = model.transcribe(
                    str(chunk_file),
                    language=language,
                    vad_filter=vad_filter,
                )

                chunk_lines: list[str] = []

                for segment in segments:
                    segment_text = segment.text.strip()
                    if not segment_text:
                        continue

                    # Ajustamos timestamps al tiempo global del archivo.
                    global_start = chunk_start_seconds + float(segment.start)
                    global_end = chunk_start_seconds + float(segment.end)

                    line = (
                        f"[{format_seconds(global_start)} - {format_seconds(global_end)}] "
                        f"{segment_text}"
                    )
                    chunk_lines.append(line)

                if chunk_lines:
                    full_text_parts.append("\n".join(chunk_lines))

                processed_chunks += 1

                if logger:
                    logger.info(
                        "Chunk transcrito correctamente | archivo=%s | chunk=%s | idioma_detectado=%s",
                        audio_path.name,
                        chunk_file.name,
                        getattr(info, "language", "n/a"),
                    )

            except Exception as exc:
                failed_chunks += 1

                if logger:
                    logger.exception(
                        "Falló un chunk de audio | archivo=%s | chunk=%s",
                        audio_path.name,
                        chunk_file.name,
                    )

                # Seguimos con el siguiente chunk.
                continue

        if processed_chunks == 0:
            raise RuntimeError("No se pudo transcribir ningún chunk del archivo.")

        final_text = "\n\n".join(full_text_parts).strip()

        if logger:
            logger.info(
                "Transcripción finalizada por chunks | archivo=%s | chunks_ok=%s | chunks_error=%s | chars=%s",
                audio_path.name,
                processed_chunks,
                failed_chunks,
                len(final_text),
            )

        if not final_text and logger:
            logger.warning(
                "Transcripción vacía | archivo=%s | "
                "Posibles causas: audio sin voz detectable, idioma incorrecto ('%s'), "
                "o VAD demasiado agresivo (prueba audio_vad_filter=false en config.json).",
                audio_path.name,
                "es",
            )

        return final_text

    except Exception as exc:
        if logger:
            logger.exception("Falló la transcripción local | archivo=%s", audio_path.name)

        raise RuntimeError(f"Falló la transcripción local: {exc}") from exc


def format_seconds(total_seconds: float) -> str:
    """
    Convierte segundos a formato HH:MM:SS.
    """
    total_seconds = max(0, int(total_seconds))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def main() -> None:
    """
    Ejecución directa para pruebas individuales desde terminal.
    """
    print("=== TRANSCRIPCIÓN LOCAL POR CHUNKS ===")
    file_path = input("Ruta completa del audio/video: ").strip()

    try:
        result = transcribe_audio(
            file_path=file_path,
            chunk_seconds=600,
        )
        print("\n=== RESULTADO ===\n")
        print(result)

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
