"""
CSV export with utf-8-sig BOM for transparent Excel compatibility on Windows.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.core.logging_utils import get_logger

logger = get_logger(__name__)


def export_csv(
    df: pd.DataFrame,
    output_path: Path,
    encoding: str = "utf-8-sig",
) -> Path:
    """
    Write DataFrame to a CSV file.
    utf-8-sig adds the BOM byte so Windows Excel opens the file without
    requiring manual encoding selection.
    Returns the path that was written.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding=encoding)
    logger.info("CSV exported: %s (%d rows)", output_path.name, len(df))
    return output_path
