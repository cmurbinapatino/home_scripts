"""
Excel export with formatting: bold headers, auto column widths, frozen first row,
and auto-filter enabled.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.core.logging_utils import get_logger

logger = get_logger(__name__)

_MAX_COL_WIDTH = 60   # Cap column width to avoid very wide columns
_MIN_COL_WIDTH = 8


def _auto_column_width(worksheet, df: pd.DataFrame) -> None:
    """Set each column's width based on the maximum content length in that column."""
    for col_idx, column in enumerate(df.columns, start=1):
        header_len = len(str(column))
        max_data_len = df[column].astype(str).str.len().max() if len(df) > 0 else 0
        col_width = max(
            _MIN_COL_WIDTH,
            min(_MAX_COL_WIDTH, int(max(header_len, max_data_len)) + 2),
        )
        col_letter = worksheet.cell(row=1, column=col_idx).column_letter
        worksheet.column_dimensions[col_letter].width = col_width


def export_excel(
    df: pd.DataFrame,
    output_path: Path,
    sheet_name: str = "evidencia",
    freeze_panes: bool = True,
    auto_filter: bool = True,
) -> Path:
    """
    Write DataFrame to an .xlsx file.

    Applies:
    - Bold, light-blue background for the header row.
    - Column widths auto-sized from content.
    - Frozen first row for easy scrolling.
    - Auto-filter on all columns.

    Returns the path that was written.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("openpyxl not installed. Run: pip install openpyxl") from exc

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
        ws = writer.sheets[sheet_name]

        # Header styling
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="2E6DA4")
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill

        # Auto column widths
        _auto_column_width(ws, df)

        # Freeze first row
        if freeze_panes:
            ws.freeze_panes = "A2"

        # Auto-filter
        if auto_filter and len(df.columns) > 0:
            last_col = get_column_letter(len(df.columns))
            ws.auto_filter.ref = f"A1:{last_col}1"

    logger.info("Excel exported: %s (%d rows)", output_path.name, len(df))
    return output_path
