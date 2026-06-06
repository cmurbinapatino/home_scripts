"""Tests for src/core/paths.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.paths import PATHS, ProjectPaths


def test_project_root_has_requirements():
    assert (PATHS.root / "requirements.txt").exists()


def test_all_paths_are_path_objects():
    for attr in ("data_dir", "input_dir", "processed_dir", "exports_dir", "cache_dir",
                 "config_dir", "settings_file", "search_terms_file", "log_file"):
        assert isinstance(getattr(PATHS, attr), Path), f"{attr} is not a Path"


def test_processed_json_naming():
    p = PATHS.processed_json("tutela_001")
    assert p.name == "tutela_001.json"
    assert p.parent == PATHS.processed_dir


def test_export_file_naming():
    p = PATHS.export_file("EXP001", "csv")
    assert p.name == "EXP001_evidencia.csv"


def test_cache_file_naming():
    p = PATHS.cache_file("EXP001", "matches")
    assert p.name == "EXP001_matches.jsonl"


def test_ensure_dirs_creates_directories(tmp_path):
    pp = ProjectPaths(root=tmp_path)
    (tmp_path / "requirements.txt").touch()
    pp.ensure_dirs()
    assert pp.input_dir.exists()
    assert pp.processed_dir.exists()
    assert pp.exports_dir.exists()
    assert pp.cache_dir.exists()
