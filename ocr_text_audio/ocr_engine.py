"""Run high-accuracy OCR for images and PDFs using preprocessing plus Tesseract."""

from __future__ import annotations

# json para leer la ruta de Tesseract desde config.json.
import json

# logging para registrar cada etapa del pipeline.
import logging

# shutil para detectar tesseract en el PATH del sistema.
import shutil

# Path para manejo robusto de rutas.
from pathlib import Path

# Tipado opcional.
from typing import Optional

# pytesseract llama al ejecutable de Tesseract desde Python
# y ejecuta el OCR sobre la imagen PIL limpia.
import pytesseract

# PIL.Image como formato de entrada/salida entre módulos del pipeline.
from PIL import Image

# Módulo 1: convierte cada página del PDF en imagen PIL de alta resolución.
from pdf_to_images import pdf_to_images

# Módulo 2: limpia y prepara la imagen con OpenCV antes del OCR.
from image_preprocess import preprocess_image


IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"
}


def resolve_tesseract_cmd(configured_cmd: str | None = None) -> str | None:
    """
    Localiza el ejecutable de Tesseract en:
    1. Ruta configurada explícitamente en config.json o por parámetro.
    2. Rutas típicas de instalación en Windows.
    3. PATH del sistema operativo.

    Devuelve la ruta encontrada o None si no se encuentra.
    """
    candidates: list[str] = []

    if configured_cmd:
        candidates.append(configured_cmd)

    candidates.extend([
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ])

    for candidate in candidates:
        if Path(candidate).exists():
            return candidate

    found = shutil.which("tesseract")
    if found:
        return found

    return None


def _load_tesseract_cmd_from_config() -> str | None:
    """
    Lee config.json para recuperar la ruta de Tesseract configurada.
    Si config.json no existe o está malformado, intenta detección automática.
    """
    config_file = Path(__file__).resolve().parent / "config.json"

    if not config_file.exists():
        return resolve_tesseract_cmd()

    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
        return resolve_tesseract_cmd(data.get("tesseract_cmd"))
    except (json.JSONDecodeError, OSError):
        return resolve_tesseract_cmd()


def _run_tesseract(
    image: Image.Image,
    languages: str,
    psm: int,
    oem: int,
) -> str:
    """
    Ejecuta pytesseract sobre una imagen PIL ya limpia y devuelve el texto.

    psm (Page Segmentation Mode):
    - 3: automático, recomendado para documentos completos con párrafos.
    - 6: bloque de texto uniforme, útil para tablas o formularios.
    - 11: texto disperso, útil para documentos con texto en múltiples columnas.

    oem (OCR Engine Mode):
    - 3: usa LSTM si está disponible (default y más preciso).
    - 1: solo LSTM (más preciso pero más lento).
    """
    config_str = f"--oem {oem} --psm {psm}"
    text = pytesseract.image_to_string(image, lang=languages, config=config_str)
    return text.strip()


def extract_text_from_image_clean(
    file_path: str | Path,
    languages: str = "spa+eng",
    tesseract_cmd: str | None = None,
    denoise_strength: int = 10,
    binarize_method: str = "otsu",
    apply_deskew: bool = True,
    apply_morphology: bool = True,
    psm: int = 3,
    oem: int = 3,
    logger: Optional[logging.Logger] = None,
) -> str:
    """
    OCR de alta precisión sobre una imagen con preprocesamiento OpenCV completo.

    Pipeline:
    1. Carga la imagen con Pillow.
    2. Limpia con OpenCV: grises → denoise → threshold → morfología → deskew.
    3. Ejecuta pytesseract sobre la imagen limpia.

    Devuelve el texto extraído como string.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    suffix = path.suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        raise ValueError(f"Formato no soportado para OCR de imagen: {suffix}")

    resolved_cmd = tesseract_cmd or _load_tesseract_cmd_from_config()
    if not resolved_cmd:
        raise FileNotFoundError(
            "No se encontró Tesseract. "
            "Instálalo o configura 'tesseract_cmd' en config.json."
        )

    pytesseract.pytesseract.tesseract_cmd = resolved_cmd

    try:
        with Image.open(path) as img:
            clean_img = preprocess_image(
                img,
                denoise_strength=denoise_strength,
                binarize_method=binarize_method,
                apply_deskew=apply_deskew,
                apply_morphology=apply_morphology,
                logger=logger,
            )

        result = _run_tesseract(clean_img, languages=languages, psm=psm, oem=oem)

        if logger:
            logger.info(
                "ocr_engine | imagen OK | archivo=%s | chars=%s",
                path.name,
                len(result),
            )

        return result

    except Exception as exc:
        if logger:
            logger.exception(
                "ocr_engine | ERROR en imagen | archivo=%s",
                path.name,
            )
        raise RuntimeError(f"Falló el OCR de imagen: {exc}") from exc


def extract_text_from_pdf_clean(
    file_path: str | Path,
    languages: str = "spa+eng",
    tesseract_cmd: str | None = None,
    dpi: int = 300,
    denoise_strength: int = 10,
    binarize_method: str = "otsu",
    apply_deskew: bool = True,
    apply_morphology: bool = True,
    psm: int = 3,
    oem: int = 3,
    logger: Optional[logging.Logger] = None,
) -> str:
    """
    OCR de alta precisión sobre un PDF con preprocesamiento OpenCV por página.

    Pipeline por cada página:
    1. pdf2image renderiza la página a imagen PIL a alta resolución (DPI configurable).
    2. OpenCV limpia la imagen: grises → denoise → threshold → morfología → deskew.
    3. pytesseract extrae el texto de la imagen limpia.

    Las páginas se concatenan con separadores '===== PÁGINA N ====='.
    Si una página falla, registra el error y continúa con la siguiente.

    Devuelve el texto completo de todas las páginas como string.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Se esperaba un PDF, se recibió: {path.suffix}")

    resolved_cmd = tesseract_cmd or _load_tesseract_cmd_from_config()
    if not resolved_cmd:
        raise FileNotFoundError(
            "No se encontró Tesseract. "
            "Instálalo o configura 'tesseract_cmd' en config.json."
        )

    pytesseract.pytesseract.tesseract_cmd = resolved_cmd

    if logger:
        logger.info(
            "ocr_engine | PDF START | archivo=%s | dpi=%s",
            path.name,
            dpi,
        )

    pages = pdf_to_images(file_path=path, dpi=dpi, logger=logger)
    page_texts: list[str] = []

    for page_number, page_image in pages:
        try:
            clean_img = preprocess_image(
                page_image,
                denoise_strength=denoise_strength,
                binarize_method=binarize_method,
                apply_deskew=apply_deskew,
                apply_morphology=apply_morphology,
                logger=logger,
            )

            page_text = _run_tesseract(
                clean_img,
                languages=languages,
                psm=psm,
                oem=oem,
            )

            page_texts.append(
                f"===== PÁGINA {page_number} =====\n{page_text}".strip()
            )

            if logger:
                logger.info(
                    "ocr_engine | PDF página OK | archivo=%s | pagina=%s/%s | chars=%s",
                    path.name,
                    page_number,
                    len(pages),
                    len(page_text),
                )

        except Exception as page_exc:
            page_texts.append(
                f"===== PÁGINA {page_number} =====\n[ERROR OCR EN ESTA PÁGINA] {page_exc}"
            )

            if logger:
                logger.exception(
                    "ocr_engine | PDF página ERROR | archivo=%s | pagina=%s",
                    path.name,
                    page_number,
                )

    result = "\n\n".join(page_texts).strip()

    if logger:
        logger.info(
            "ocr_engine | PDF DONE | archivo=%s | paginas=%s | chars_total=%s",
            path.name,
            len(pages),
            len(result),
        )

    return result


def main() -> None:
    """
    Ejecución directa para probar el pipeline completo desde terminal.
    Acepta imágenes o PDFs.
    """
    print("=== OCR LIMPIO (pdf2image + OpenCV + pytesseract) ===")
    file_path = input("Ruta completa de la imagen o PDF: ").strip()

    suffix = Path(file_path).suffix.lower()

    try:
        if suffix == ".pdf":
            result = extract_text_from_pdf_clean(file_path=file_path)
        elif suffix in IMAGE_EXTENSIONS:
            result = extract_text_from_image_clean(file_path=file_path)
        else:
            print(f"[ERROR] Formato no soportado: {suffix}")
            return

        print("\n=== TEXTO EXTRAÍDO ===\n")
        print(result)

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
