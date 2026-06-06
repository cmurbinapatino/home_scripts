"""Build, export, and summarize tabular OCR results."""

from __future__ import annotations

# logging para registrar exportaciones y errores.
import logging

# re para detectar separadores de página en el texto OCR.
import re

# datetime para registrar el momento exacto del procesamiento.
from datetime import datetime

# Path para manejo robusto de rutas de salida.
from pathlib import Path

# Tipado opcional.
from typing import Optional

# pandas estructura los resultados OCR por página y por archivo,
# y los exporta a CSV para revisión o análisis posterior.
import pandas as pd


def build_results_dataframe(
    file_name: str,
    page_texts: list[tuple[int, str]],
) -> pd.DataFrame:
    """
    Construye un DataFrame con los resultados OCR de un archivo.

    Columnas generadas:
    - timestamp   : momento ISO del procesamiento.
    - file_name   : nombre del archivo fuente.
    - page        : número de página (1 para imágenes individuales).
    - char_count  : cantidad de caracteres extraídos en esa página.
    - text        : texto OCR completo de esa página.

    Parámetros:
    - file_name  : nombre del archivo procesado (solo el nombre, sin ruta completa).
    - page_texts : lista de tuplas (número_página, texto_extraído).
    """
    now = datetime.now().isoformat()

    rows = [
        {
            "timestamp": now,
            "file_name": file_name,
            "page": page_number,
            "char_count": len(text),
            "text": text,
        }
        for page_number, text in page_texts
    ]

    return pd.DataFrame(rows, columns=["timestamp", "file_name", "page", "char_count", "text"])


def results_from_full_text(
    file_name: str,
    full_text: str,
) -> pd.DataFrame:
    """
    Convierte el texto completo producido por ocr_engine en un DataFrame con una fila por página.

    Detecta separadores del formato '===== PÁGINA N =====' generados por
    extract_text_from_pdf_clean() en ocr_engine.py.

    Si no hay separadores (imagen individual), registra todo el texto como página 1.
    """
    pattern = r"={5}\s*PÁGINA\s+(\d+)\s*={5}"
    parts = re.split(pattern, full_text)

    if len(parts) <= 1:
        return build_results_dataframe(file_name, [(1, full_text.strip())])

    page_texts: list[tuple[int, str]] = []

    i = 1
    while i + 1 < len(parts):
        page_number = int(parts[i])
        page_text = parts[i + 1].strip()
        page_texts.append((page_number, page_text))
        i += 2

    return build_results_dataframe(file_name, page_texts)


def export_results_to_csv(
    df: pd.DataFrame,
    output_path: str | Path,
    append: bool = True,
    logger: Optional[logging.Logger] = None,
) -> Path:
    """
    Exporta un DataFrame de resultados OCR a un archivo CSV.

    Si append=True y el archivo ya existe, agrega las filas nuevas
    sin duplicar el encabezado (útil para procesamiento por lotes).
    Si append=False, sobreescribe el archivo.

    Devuelve la ruta del archivo CSV generado.
    """
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    write_header = not (append and out_path.exists())
    mode = "a" if (append and out_path.exists()) else "w"

    df.to_csv(
        out_path,
        mode=mode,
        index=False,
        header=write_header,
        encoding="utf-8",
    )

    if logger:
        logger.info(
            "ocr_results | export_csv | archivo=%s | filas=%s | append=%s | STATUS=OK",
            out_path.name,
            len(df),
            append,
        )

    return out_path


def export_results_to_excel(
    df: pd.DataFrame,
    output_path: str | Path,
    sheet_name: str = "OCR",
    logger: Optional[logging.Logger] = None,
) -> Path:
    """
    Exporta un DataFrame de resultados OCR a un archivo Excel (.xlsx).

    Siempre sobreescribe el archivo si ya existe.
    Útil para revisión manual del texto extraído por página.

    Devuelve la ruta del archivo Excel generado.
    """
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    df.to_excel(out_path, index=False, sheet_name=sheet_name)

    if logger:
        logger.info(
            "ocr_results | export_excel | archivo=%s | filas=%s | STATUS=OK",
            out_path.name,
            len(df),
        )

    return out_path


def summarize_results(df: pd.DataFrame) -> pd.DataFrame:
    """
    Genera un resumen por archivo con total de páginas y caracteres.

    Columnas del resumen:
    - file_name      : nombre del archivo.
    - total_pages    : número de páginas procesadas.
    - total_chars    : total de caracteres extraídos.
    - avg_chars_page : promedio de caracteres por página.
    """
    return (
        df.groupby("file_name")
        .agg(
            total_pages=("page", "count"),
            total_chars=("char_count", "sum"),
            avg_chars_page=("char_count", "mean"),
        )
        .reset_index()
        .round({"avg_chars_page": 1})
    )


def main() -> None:
    """
    Ejecución directa para exportar los resultados OCR de un .txt a CSV.
    Lee el .txt producido por ocr_engine y genera un CSV estructurado.
    """
    print("=== EXPORTAR RESULTADOS OCR A CSV (pandas) ===")
    txt_path = input("Ruta del archivo .txt con texto OCR: ").strip()

    try:
        content = Path(txt_path).read_text(encoding="utf-8")
        file_name = Path(txt_path).name

        df = results_from_full_text(file_name, content)

        out_csv = Path(txt_path).parent / (Path(txt_path).stem + "_resultados.csv")
        export_results_to_csv(df, out_csv, append=False)

        summary = summarize_results(df)

        print(f"[OK] Resultados exportados: {out_csv}")
        print(f"     Filas: {len(df)} | Columnas: {list(df.columns)}")
        print("\nResumen:")
        print(summary.to_string(index=False))

    except Exception as exc:
        print(f"[ERROR] {exc}")


if __name__ == "__main__":
    main()
