"""Render PDF pages to images for downstream OCR processing."""

from __future__ import annotations

# logging para registrar el progreso de cada página convertida.
import logging

# Path para manejo robusto de rutas.
from pathlib import Path

# Tipado opcional.
from typing import Optional

# pypdfium2 renderiza cada página del PDF en imagen PIL de alta resolución.
# Es autocontenido: no requiere Poppler ni binarios externos en el sistema.
# Ya estaba en el entorno original del proyecto.
import pypdfium2 as pdfium

# PIL.Image es el tipo de imagen que devuelve pypdfium2 y que consume el resto del pipeline.
from PIL import Image


DEFAULT_DPI = 300

# pypdfium2 trabaja con "scale" relativo a 72 DPI (resolución base de PDF).
# Para convertir: scale = dpi / 72
_PDF_BASE_DPI = 72.0


def validate_pdf_file(file_path: str | Path) -> Path:
    """
    Valida que el archivo exista, sea un archivo real y tenga extensión .pdf.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    if not path.is_file():
        raise ValueError(f"La ruta no corresponde a un archivo válido: {path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError(f"El archivo no es un PDF: {path.suffix}")

    return path


def pdf_to_images(
    file_path: str | Path,
    dpi: int = DEFAULT_DPI,
    logger: Optional[logging.Logger] = None,
) -> list[tuple[int, Image.Image]]:
    """
    Convierte cada página del PDF en una imagen PIL de alta resolución.

    Usa pypdfium2 como backend (autocontenido, sin dependencias externas).
    Mayor DPI = mayor detalle y mejor precisión OCR, pero más uso de RAM.
    300 DPI es el estándar recomendado para documentos escaneados.

    Parámetros:
    - file_path: ruta al archivo PDF.
    - dpi: resolución en dots per inch (300 recomendado para OCR preciso).
    - logger: logger opcional para registro de progreso.

    Devuelve:
    - lista de tuplas (número_de_página, imagen_PIL).
      El número de página comienza en 1.
    """
    input_path = validate_pdf_file(file_path)
    scale = dpi / _PDF_BASE_DPI

    if logger:
        logger.info(
            "pdf_to_images | archivo=%s | dpi=%s | scale=%.2f | STATUS=START",
            input_path.name,
            dpi,
            scale,
        )

    try:
        pdf = pdfium.PdfDocument(str(input_path))
    except Exception as exc:
        if logger:
            logger.exception(
                "pdf_to_images | archivo=%s | STATUS=ERROR | exc=%s",
                input_path.name,
                exc,
            )
        raise RuntimeError(f"No se pudo abrir el PDF: {exc}") from exc

    result: list[tuple[int, Image.Image]] = []

    for page_index in range(len(pdf)):
        page_number = page_index + 1
        try:
            page = pdf[page_index]
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil()
            result.append((page_number, pil_image))

            if logger:
                logger.info(
                    "pdf_to_images | archivo=%s | pagina=%s/%s | STATUS=OK",
                    input_path.name,
                    page_number,
                    len(pdf),
                )

        except Exception as page_exc:
            if logger:
                logger.exception(
                    "pdf_to_images | archivo=%s | pagina=%s | STATUS=ERROR | exc=%s",
                    input_path.name,
                    page_number,
                    page_exc,
                )
            raise RuntimeError(
                f"Error renderizando página {page_number} de {input_path.name}: {page_exc}"
            ) from page_exc

    if logger:
        logger.info(
            "pdf_to_images | archivo=%s | total_paginas=%s | STATUS=DONE",
            input_path.name,
            len(result),
        )

    return result


def main() -> None:
    """
    Ejecución directa para pruebas desde terminal.
    Convierte un PDF en imágenes PNG en una subcarpeta junto al archivo.
    """
    print("=== PDF → IMÁGENES (pypdfium2) ===")
    file_path = input("Ruta completa del PDF: ").strip()

    try:
        pages = pdf_to_images(file_path=file_path)
        out_dir = Path(file_path).parent / (Path(file_path).stem + "_paginas")
        out_dir.mkdir(parents=True, exist_ok=True)

        for page_number, image in pages:
            out_path = out_dir / f"pagina_{page_number:03d}.png"
            image.save(str(out_path))
            print(f"[OK] Página {page_number} guardada: {out_path}")

        print(f"\n[OK] {len(pages)} páginas guardadas en: {out_dir}")

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
