"""
Centralised path resolution for the project.

All modules import PATHS from here — never hardcode directory names elsewhere.
"""

from __future__ import annotations

from pathlib import Path


def _find_project_root() -> Path:
    """Walk up from this file until we find requirements.txt as the sentinel."""
    current = Path(__file__).resolve()
    for parent in [current, *current.parents]:
        if (parent / "requirements.txt").exists():
            return parent
    # Fallback: two levels up from src/core/
    return Path(__file__).resolve().parent.parent.parent


class ProjectPaths:
    """Single source of truth for every filesystem path used in the project."""

    def __init__(self, root: Path | None = None) -> None:
        self.root: Path = root or _find_project_root()

        # Data subdirectories
        self.data_dir: Path = self.root / "data"
        self.input_dir: Path = self.data_dir / "input"
        self.processed_dir: Path = self.data_dir / "processed"
        self.exports_dir: Path = self.data_dir / "exports"
        self.cache_dir: Path = self.data_dir / "cache"

        # Config
        self.config_dir: Path = self.root / "config"
        self.settings_file: Path = self.config_dir / "settings.yaml"
        self.search_terms_file: Path = self.config_dir / "search_terms.json"

        # Logging
        self.log_file: Path = self.cache_dir / "pipeline.log"

    def ensure_dirs(self) -> None:
        """Create all data subdirectories if they do not exist."""
        for path in (
            self.input_dir,
            self.processed_dir,
            self.exports_dir,
            self.cache_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def processed_json(self, doc_id: str) -> Path:
        """Return the path for a document's intermediate JSON file."""
        return self.processed_dir / f"{doc_id}.json"

    def export_file(self, expediente_id: str, extension: str) -> Path:
        """Return the path for an export file (csv, xlsx, json)."""
        return self.exports_dir / f"{expediente_id}_evidencia.{extension}"

    def cache_file(self, expediente_id: str, suffix: str) -> Path:
        """Return a cache file path for a given expediente and suffix."""
        return self.cache_dir / f"{expediente_id}_{suffix}.jsonl"


# Module-level singleton — import this everywhere
PATHS = ProjectPaths()
