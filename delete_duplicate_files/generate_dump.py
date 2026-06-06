"""Generate a deterministic folder listing from the path in folder.json."""

import json
import os
from pathlib import Path

# Resolve the config file relative to this script's location
script_dir = Path(__file__).parent
config_path = script_dir / "folder.json"

# Load the target folder path from config
with open(config_path, "r", encoding="utf-8") as f:
    config = json.load(f)

main_folder = Path(config["folder"])

# Abort early if the target folder doesn't exist
if not main_folder.exists():
    raise FileNotFoundError(f"Folder not found: {main_folder}")

lines = []

# Walk the entire directory tree under main_folder
for root, dirs, files in os.walk(main_folder):
    root_path = Path(root)

    # Build the path relative to main_folder for display purposes
    relative_root = root_path.relative_to(main_folder)
    prefix = str(relative_root) if str(relative_root) != "." else ""

    # Sort so output is deterministic
    dirs.sort()
    files.sort()

    # Emit one [DIR] line per subdirectory
    for d in dirs:
        folder_line = f"[DIR]  {(prefix + os.sep + d).lstrip(os.sep)}" if prefix else f"[DIR]  {d}"
        lines.append(folder_line)

    # Emit one [FILE] line per file that has an extension
    for file in files:
        if Path(file).suffix:
            file_line = f"[FILE] {(prefix + os.sep + file).lstrip(os.sep)}" if prefix else f"[FILE] {file}"
            lines.append(file_line)

# Write the collected listing to the configured dump file inside the target folder
dump_path = main_folder / config.get("dump_filename", "dump.txt")
with open(dump_path, "w", encoding="utf-8") as f:
    f.write(f"Root: {main_folder}\n")
    f.write("=" * 60 + "\n")
    f.write("\n".join(lines))
    f.write("\n")

print(f"dump.txt created with {len(lines)} entries.")
