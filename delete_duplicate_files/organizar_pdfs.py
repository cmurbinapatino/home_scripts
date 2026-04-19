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
DOCUMENT_EXTS     = {".pdf", ".jpg", ".png", ".docx", ".md", ".txt", ".xlsx"}
ARCHIVE_MEDIA_EXTS = {".zip", ".rar", ".mp4", ".mp3", ".aac"}
IGNORED_EXTS      = {".eml"}
ALL_SUPPORTED     = DOCUMENT_EXTS | ARCHIVE_MEDIA_EXTS

# ---------------------------------------------------------------------------
# Config  (path always relative to this script, long-path prefix preserved)
# ---------------------------------------------------------------------------
script_dir  = Path(__file__).parent
with open(script_dir / "folder.json", "r", encoding="utf-8") as f:
    config = json.load(f)

base_folder = Path("\\\\?\\" + config["folder"])
ocr_folder  = base_folder / "files_ocr"
dup_folder  = base_folder / "files_duplicated"
ocr_folder.mkdir(exist_ok=True)
dup_folder.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def has_ocr(path: Path) -> bool:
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
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_dest(folder: Path, filename: str) -> Path:
    stem   = Path(filename).stem
    suffix = Path(filename).suffix
    dest   = folder / filename
    n = 1
    while dest.exists():
        dest = folder / f"{stem}_{n}{suffix}"
        n += 1
    return dest


def move_to_dup(path: Path) -> None:
    if path.exists():
        shutil.move(str(path), str(resolve_dest(dup_folder, path.name)))


def move_best_to_ocr(best: Path) -> None:
    """Move the most-recent OCR copy to files_ocr; if a copy already exists
    there, keep whichever is newer and send the other to files_duplicated."""
    dest_ocr = ocr_folder / best.name
    if dest_ocr.exists():
        if best.stat().st_mtime > dest_ocr.stat().st_mtime:
            shutil.move(str(dest_ocr), str(resolve_dest(dup_folder, dest_ocr.name)))
            shutil.move(str(best), str(dest_ocr))
        else:
            move_to_dup(best)
    else:
        shutil.move(str(best), str(dest_ocr))


# ---------------------------------------------------------------------------
# Core dispatcher – routes a confirmed duplicate group
# ---------------------------------------------------------------------------
def process_duplicates(group: list[Path]) -> None:
    pdf_files   = [f for f in group if f.suffix.lower() == ".pdf"]
    other_files = [f for f in group if f.suffix.lower() != ".pdf"]

    # PDFs: OCR-aware routing
    if pdf_files:
        ocr_map     = {f: has_ocr(f) for f in pdf_files if f.exists()}
        ocr_files   = [f for f, ok in ocr_map.items() if ok]
        noocr_files = [f for f, ok in ocr_map.items() if not ok]

        if ocr_files:
            best = max(ocr_files, key=lambda f: f.stat().st_mtime)
            move_best_to_ocr(best)
            for f in ocr_files:        # remaining OCR copies → duplicates
                move_to_dup(f)
        for f in noocr_files:
            move_to_dup(f)

    # Non-PDF duplicates → files_duplicated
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
        if ext in IGNORED_EXTS or ext not in ALL_SUPPORTED:
            continue
        all_files.append(current / file)

# ---------------------------------------------------------------------------
# Pass 1 – group by (name, size)  →  confirmed duplicates
# ---------------------------------------------------------------------------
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
