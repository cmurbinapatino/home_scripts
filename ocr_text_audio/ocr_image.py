"""Extract text directly from image or PDF files with pytesseract."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Optional

import pypdfium2 as pdfium
import pytesseract
from PIL import Image


IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"
}

PDF_EXTENSIONS = {".pdf"}


def resolve_tesseract_cmd(configured_cmd: str | None = None) -> str | None:
    """
    Busca Tesseract en:
    1. ruta configurada
    2. rutas típicas de Windows
    3. PATH del sistema
    """
    candidates = []

    if configured_cmd:
        candidates.append(configured_cmd)

    candidates.extend(
        [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
    )

    for candidate in candidates:
        if Path(candidate).exists():
            return candidate

    found = shutil.which("tesseract")
    if found:
        return found

    return None


def load_tesseract_cmd_from_config() -> str | None:
    """
    Lee config.json para recuperar la ruta de Tesseract.
    """
    config_file = Path(__file__).resolve().parent / "config.json"

    if not config_file.exists():
        return resolve_tesseract_cmd()

    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
        configured_cmd = data.get("tesseract_cmd")
        return resolve_tesseract_cmd(configured_cmd)
    except (json.JSONDecodeError, OSError):
        # config.json ilegible o con JSON inválido; usamos detección automática.
        return resolve_tesseract_cmd()


def validate_input_file(file_path: str | Path) -> Path:
    """
    Valida que el archivo exista y que sea imagen o PDF.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    if not path.is_file():
        raise ValueError(f"La ruta no corresponde a un archivo válido: {path}")

    suffix = path.suffix.lower()
    if suffix not in IMAGE_EXTENSIONS and suffix not in PDF_EXTENSIONS:
        raise ValueError(f"Formato no soportado para OCR: {suffix}")

    return path


def image_to_text(
    image: Image.Image,
    languages: str,
) -> str:
    """
    Ejecuta OCR sobre una imagen PIL ya cargada.
    """
    rgb_image = image.convert("RGB")
    text = pytesseract.image_to_string(rgb_image, lang=languages)
    return text.strip()


def extract_text_from_image(
    file_path: str | Path,
    languages: str = "spa+eng",
    tesseract_cmd: str | None = None,
    pdf_scale: float = 2.0,
    logger: Optional[logging.Logger] = None,
) -> str:
    """
    OCR local para imágenes y PDF.

    - Si es imagen: OCR directo
    - Si es PDF: renderiza cada página a imagen y luego hace OCR
    """
    input_path = validate_input_file(file_path)

    resolved_tesseract_cmd = tesseract_cmd or load_tesseract_cmd_from_config()
    if not resolved_tesseract_cmd:
        raise FileNotFoundError(
            "No se encontró Tesseract. Instálalo o configura 'tesseract_cmd' en config.json."
        )

    pytesseract.pytesseract.tesseract_cmd = resolved_tesseract_cmd

    suffix = input_path.suffix.lower()

    try:
        if suffix in IMAGE_EXTENSIONS:
            with Image.open(input_path) as img:
                result = image_to_text(img, languages=languages)

            if logger:
                logger.info("OCR imagen OK | archivo=%s", input_path.name)

            return result

        # Caso PDF
        if suffix in PDF_EXTENSIONS:
            pdf = pdfium.PdfDocument(str(input_path))
            page_texts: list[str] = []

            for page_index in range(len(pdf)):
                try:
                    page = pdf[page_index]
                    bitmap = page.render(scale=pdf_scale)
                    pil_image = bitmap.to_pil()

                    page_text = image_to_text(pil_image, languages=languages)

                    page_texts.append(
                        f"===== PÁGINA {page_index + 1} =====\n{page_text}".strip()
                    )

                    if logger:
                        logger.info(
                            "OCR PDF página OK | archivo=%s | pagina=%s",
                            input_path.name,
                            page_index + 1,
                        )

                except Exception as page_exc:
                    page_texts.append(
                        f"===== PÁGINA {page_index + 1} =====\n[ERROR OCR EN ESTA PÁGINA] {page_exc}"
                    )

                    if logger:
                        logger.exception(
                            "OCR PDF página ERROR | archivo=%s | pagina=%s",
                            input_path.name,
                            page_index + 1,
                        )

            result = "\n\n".join(page_texts).strip()

            if logger:
                logger.info("OCR PDF OK | archivo=%s | paginas=%s", input_path.name, len(pdf))

            return result

        raise ValueError(f"Formato no soportado para OCR: {suffix}")

    except Exception as exc:
        if logger:
            logger.exception("Falló OCR local | archivo=%s", input_path.name)

        raise RuntimeError(f"Falló el OCR local: {exc}") from exc


def main() -> None:
    print("=== OCR LOCAL IMAGEN / PDF ===")
    file_path = input("Ruta completa de la imagen o PDF: ").strip()

    try:
        result = extract_text_from_image(file_path=file_path)
        print("\n=== TEXTO EXTRAÍDO ===\n")
        print(result)

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
