"""
JSON export using orjson for speed and correct date serialization.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

import orjson
import pandas as pd

from src.core.logging_utils import get_logger

logger = get_logger(__name__)


def _default_serializer(obj: Any) -> Any:
    """Handle types not natively supported by orjson (e.g. pandas NA)."""
    if isinstance(obj, (datetime.date, datetime.datetime)):
        return obj.isoformat()
    if pd.isna(obj):
        return None
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def export_json(
    df: pd.DataFrame,
    output_path: Path,
    indent: int = 2,
) -> Path:
    """
    Serialize DataFrame to a JSON file (records orientation).
    Handles date columns, NaN/NA values, and numpy scalar types.
    Returns the path that was written.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Convert to Python-native types first
    records = df.where(pd.notnull(df), None).to_dict(orient="records")

    options = orjson.OPT_INDENT_2 if indent >= 2 else 0
    payload = orjson.dumps(records, default=_default_serializer, option=options)
    output_path.write_bytes(payload)

    logger.info("JSON exported: %s (%d records)", output_path.name, len(records))
    return output_path


def export_summary_json(
    expediente_id: str,
    documents: list[str],
    total_matches: int,
    themes_found: list[str],
    date_range: tuple[str, str],
    output_path: Path,
) -> Path:
    """
    Write a lightweight summary JSON for quick review.
    Useful for indexing results without opening the full evidence file.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    summary = {
        "expediente_id": expediente_id,
        "documentos": documents,
        "total_coincidencias": total_matches,
        "temas_detectados": themes_found,
        "rango_fechas": {
            "inicio": date_range[0],
            "fin": date_range[1],
        },
    }
    output_path.write_bytes(orjson.dumps(summary, option=orjson.OPT_INDENT_2))
    logger.info("Summary JSON exported: %s", output_path.name)
    return output_path
