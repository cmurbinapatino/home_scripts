"""Preprocess images for OCR with grayscale, denoise, binarize, and deskew steps."""

from __future__ import annotations

# logging para registrar el resultado de cada paso de limpieza.
import logging

# Path para la función main() standalone.
from pathlib import Path

# Tipado opcional.
from typing import Optional

# numpy es la base de arreglos numéricos para procesar imágenes con OpenCV.
import numpy as np

# opencv-python (cv2) aplica limpieza previa a la imagen:
# conversión a grises, reducción de ruido, binarización (threshold),
# operaciones morfológicas y corrección de inclinación (deskew).
import cv2

# PIL.Image es el formato de entrada/salida para integración con el resto del pipeline.
from PIL import Image


def pil_to_bgr(image: Image.Image) -> np.ndarray:
    """
    Convierte una imagen PIL (RGB/RGBA) a array numpy en formato BGR para OpenCV.

    OpenCV trabaja en BGR por defecto; PIL trabaja en RGB.
    """
    rgb = image.convert("RGB")
    return cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)


def grayscale(bgr: np.ndarray) -> np.ndarray:
    """
    Convierte imagen BGR a escala de grises.

    Reduce los 3 canales de color a 1 canal de intensidad,
    simplificando el procesamiento de umbralización y OCR.
    """
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)


def denoise(gray: np.ndarray, strength: int = 10) -> np.ndarray:
    """
    Reduce el ruido de la imagen en escala de grises preservando bordes y texto.

    Usa fastNlMeansDenoising, que aplica filtrado no local: compara parches
    similares en la imagen para distinguir señal (texto) de ruido.

    strength: fuerza del filtro (10 es adecuado para documentos escaneados).
    """
    return cv2.fastNlMeansDenoising(
        gray,
        None,
        h=strength,
        templateWindowSize=7,
        searchWindowSize=21,
    )


def binarize(gray: np.ndarray, method: str = "otsu") -> np.ndarray:
    """
    Binariza la imagen (blanco/negro) para maximizar el contraste del texto.

    method:
    - "otsu": umbral global automático. Funciona bien con fondo uniforme.
    - "adaptive": umbral local por bloques. Mejor para iluminación desigual o sombras.
    """
    if method == "adaptive":
        return cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=11,
            C=2,
        )

    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


def morphological_cleanup(binary: np.ndarray) -> np.ndarray:
    """
    Aplica operaciones morfológicas para limpiar el resultado de la binarización.

    - OPEN (erosión → dilatación): elimina puntos pequeños de ruido.
    - CLOSE (dilatación → erosión): une trazos de letras partidos por ruido.

    El kernel 1×1 es conservador: limpia micro-ruido sin afectar el texto.
    """
    kernel = np.ones((1, 1), np.uint8)
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel)
    return closed


def deskew(gray: np.ndarray) -> np.ndarray:
    """
    Corrige la inclinación (skew) de la imagen detectando el ángulo del texto.

    Detecta el ángulo estimando el rectángulo mínimo que envuelve los píxeles
    activos (texto) y rota la imagen para alinear el texto horizontalmente.

    Solo se aplica si el ángulo estimado supera los 0.1 grados para evitar
    rotaciones innecesarias en imágenes ya bien alineadas.
    """
    inverted = cv2.bitwise_not(gray)
    coords = np.column_stack(np.where(inverted > 0))

    if coords.shape[0] < 100:
        return gray

    angle = cv2.minAreaRect(coords)[-1]

    if angle < -45:
        angle = 90 + angle

    if abs(angle) < 0.1:
        return gray

    (h, w) = gray.shape[:2]
    center = (w // 2, h // 2)
    rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)

    rotated = cv2.warpAffine(
        gray,
        rotation_matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )

    return rotated


def preprocess_image(
    image: Image.Image,
    denoise_strength: int = 10,
    binarize_method: str = "otsu",
    apply_deskew: bool = True,
    apply_morphology: bool = True,
    logger: Optional[logging.Logger] = None,
) -> Image.Image:
    """
    Pipeline completo de limpieza de imagen para OCR de alta precisión.

    Pasos en orden:
    1. PIL → BGR (numpy array para OpenCV).
    2. Conversión a escala de grises.
    3. Reducción de ruido (fastNlMeansDenoising).
    4. Binarización OTSU o adaptativa.
    5. Limpieza morfológica (opcional).
    6. Corrección de inclinación / deskew (opcional).
    7. numpy grayscale → PIL RGB (compatible con pytesseract).

    Devuelve la imagen PIL limpia, lista para pasar a pytesseract.
    """
    if logger:
        logger.info("preprocess_image | STATUS=START")

    bgr = pil_to_bgr(image)

    gray = grayscale(bgr)

    if logger:
        logger.info("preprocess_image | paso=grayscale | STATUS=OK")

    denoised = denoise(gray, strength=denoise_strength)

    if logger:
        logger.info(
            "preprocess_image | paso=denoise | strength=%s | STATUS=OK",
            denoise_strength,
        )

    binary = binarize(denoised, method=binarize_method)

    if logger:
        logger.info(
            "preprocess_image | paso=binarize | method=%s | STATUS=OK",
            binarize_method,
        )

    if apply_morphology:
        binary = morphological_cleanup(binary)
        if logger:
            logger.info("preprocess_image | paso=morphology | STATUS=OK")

    if apply_deskew:
        binary = deskew(binary)
        if logger:
            logger.info("preprocess_image | paso=deskew | STATUS=OK")

    clean_image = Image.fromarray(binary).convert("RGB")

    if logger:
        logger.info("preprocess_image | STATUS=DONE")

    return clean_image


def main() -> None:
    """
    Ejecución directa para probar el preprocesamiento sobre una imagen.
    Guarda la imagen limpia en la misma carpeta con sufijo _clean.
    """
    print("=== PREPROCESAMIENTO DE IMAGEN (OpenCV) ===")
    file_path = input("Ruta de la imagen: ").strip()

    try:
        with Image.open(file_path) as img:
            clean = preprocess_image(img)

        out_path = Path(file_path).parent / (Path(file_path).stem + "_clean.png")
        clean.save(str(out_path))
        print(f"[OK] Imagen limpia guardada en: {out_path}")

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
