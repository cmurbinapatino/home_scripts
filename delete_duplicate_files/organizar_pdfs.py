"""Organize duplicate files and route OCR-readable PDFs into a separate folder."""

import os
import json
import shutil
import hashlib
from pathlib import Path
from collections import defaultdict
import fitz  # pip install PyMuPDF

# ---------------------------------------------------------------------------
# Extension categories
# ---------------------------------------------------------------------------

# Files that may contain OCR-detectable text and need special PDF routing
DOCUMENT_EXTS     = {".pdf", ".jpg", ".png", ".docx", ".md", ".txt", ".xlsx"}

# Binary/media files: duplicates detected by name+size only (no hash needed)
ARCHIVE_MEDIA_EXTS = {".zip", ".rar", ".mp4", ".mp3", ".aac"}

# Extensions that are skipped entirely (e.g. email files)
IGNORED_EXTS      = {".eml"}

ALL_SUPPORTED     = DOCUMENT_EXTS | ARCHIVE_MEDIA_EXTS

# ---------------------------------------------------------------------------
# Config  (path always relative to this script, long-path prefix preserved)
# ---------------------------------------------------------------------------

# Load target folder from folder.json, located next to this script
script_dir  = Path(__file__).parent
with open(script_dir / "folder.json", "r", encoding="utf-8") as f:
    config = json.load(f)

# \\?\ prefix allows Windows to handle paths longer than 260 characters
base_folder = Path("\\\\?\\" + config["folder"])

# Output folders created inside the target folder (names come from folder.json)
output_folders = config.get("output_folders", {})
ocr_folder  = base_folder / output_folders.get("ocr", "files_ocr")
dup_folder  = base_folder / output_folders.get("duplicated", "files_duplicated")
ocr_folder.mkdir(exist_ok=True)
dup_folder.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def has_ocr(path: Path) -> bool:
    """Return True if any page in the PDF contains extractable text."""
    try:
        doc = fitz.open(str(path))
        for page in doc:
            if page.get_text().strip():
                doc.close()
                return True
        doc.close()
    except Exception:
        pass
    return False


def file_md5(path: Path) -> str:
    """Compute MD5 hash of a file in 64 KB chunks to keep memory usage low."""
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_dest(folder: Path, filename: str) -> Path:
    """Return a collision-free destination path inside folder.
    If filename already exists, appends _1, _2, ... until a free name is found."""
    stem   = Path(filename).stem
    suffix = Path(filename).suffix
    dest   = folder / filename
    n = 1
    while dest.exists():
        dest = folder / f"{stem}_{n}{suffix}"
        n += 1
    return dest


def move_to_dup(path: Path) -> None:
    """Move a file to files_duplicated, avoiding name collisions."""
    if path.exists():
        shutil.move(str(path), str(resolve_dest(dup_folder, path.name)))


def move_best_to_ocr(best: Path) -> None:
    """Move the most-recent OCR copy to files_ocr.
    If a file with the same name is already there, keep whichever is newer
    and send the older one to files_duplicated."""
    dest_ocr = ocr_folder / best.name
    if dest_ocr.exists():
        # Incoming file is newer → replace the one already in files_ocr
        if best.stat().st_mtime > dest_ocr.stat().st_mtime:
            shutil.move(str(dest_ocr), str(resolve_dest(dup_folder, dest_ocr.name)))
            shutil.move(str(best), str(dest_ocr))
        else:
            # Existing file is newer → incoming copy goes to duplicates
            move_to_dup(best)
    else:
        shutil.move(str(best), str(dest_ocr))


# ---------------------------------------------------------------------------
# Core dispatcher – routes a confirmed duplicate group
# ---------------------------------------------------------------------------

def process_duplicates(group: list[Path]) -> None:
    """Given a list of confirmed duplicate files, route each one:
    - PDFs with OCR text → files_ocr  (only the newest copy survives there)
    - PDFs without OCR   → files_duplicated
    - Non-PDF files      → files_duplicated
    """
    pdf_files   = [f for f in group if f.suffix.lower() == ".pdf"]
    other_files = [f for f in group if f.suffix.lower() != ".pdf"]

    # OCR-aware routing for PDFs
    if pdf_files:
        ocr_map     = {f: has_ocr(f) for f in pdf_files if f.exists()}
        ocr_files   = [f for f, ok in ocr_map.items() if ok]
        noocr_files = [f for f, ok in ocr_map.items() if not ok]

        if ocr_files:
            # Keep only the most recently modified OCR copy in files_ocr
            best = max(ocr_files, key=lambda f: f.stat().st_mtime)
            move_best_to_ocr(best)
            # All remaining OCR copies are still duplicates
            for f in ocr_files:
                move_to_dup(f)

        # PDFs with no extractable text go straight to duplicates
        for f in noocr_files:
            move_to_dup(f)

    # Non-PDF duplicates always go to files_duplicated
    for f in other_files:
        move_to_dup(f)


# ---------------------------------------------------------------------------
# Collect all supported files (output folders excluded)
# ---------------------------------------------------------------------------

all_files: list[Path] = []

for root, dirs, files in os.walk(base_folder):
    current = Path(root)

    # Prune output folders so os.walk never descends into them
    dirs[:] = [d for d in dirs if (current / d) not in (ocr_folder, dup_folder)]
    if current in (ocr_folder, dup_folder):
        continue

    for file in files:
        ext = Path(file).suffix.lower()
        # Skip explicitly ignored extensions and unsupported types
        if ext in IGNORED_EXTS or ext not in ALL_SUPPORTED:
            continue
        all_files.append(current / file)

# ---------------------------------------------------------------------------
# Pass 1 – group by (name, size)  →  confirmed duplicates
# ---------------------------------------------------------------------------
# Same name + same byte size is strong enough evidence of a duplicate
# without computing hashes for every file.

handled: set[Path] = set()

by_name_size: dict = defaultdict(list)
for f in all_files:
    by_name_size[(f.name.lower(), f.stat().st_size)].append(f)

for group in by_name_size.values():
    if len(group) < 2:
        continue
    process_duplicates(group)
    handled.update(group)

# ---------------------------------------------------------------------------
# Pass 2 – remaining DOCUMENT files: group by (size, ext) → compare MD5
#          (ARCHIVE_MEDIA files use name+size only, so they stop at pass 1)
# ---------------------------------------------------------------------------
# For documents that have the same size but different names, compute MD5
# to confirm they are truly identical before treating them as duplicates.

by_size_ext: dict = defaultdict(list)
for f in all_files:
    if f in handled or not f.exists():
        continue
    if f.suffix.lower() not in DOCUMENT_EXTS:
        continue
    by_size_ext[(f.stat().st_size, f.suffix.lower())].append(f)

for group in by_size_ext.values():
    if len(group) < 2:
        continue

    # Sub-group by MD5 — only files with identical hashes are true duplicates
    hash_groups: dict = defaultdict(list)
    for f in group:
        try:
            hash_groups[file_md5(f)].append(f)
        except Exception:
            pass

    for hgroup in hash_groups.values():
        if len(hgroup) < 2:
            continue
        process_duplicates(hgroup)

print("Proceso completado.")
