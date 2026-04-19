import json
import os
from pathlib import Path

script_dir = Path(__file__).parent
config_path = script_dir / "folder.json"

with open(config_path, "r", encoding="utf-8") as f:
    config = json.load(f)

main_folder = Path(config["folder"])

if not main_folder.exists():
    raise FileNotFoundError(f"Folder not found: {main_folder}")

lines = []
for root, dirs, files in os.walk(main_folder):
    root_path = Path(root)
    relative_root = root_path.relative_to(main_folder)
    prefix = str(relative_root) if str(relative_root) != "." else ""

    dirs.sort()
    files.sort()

    for d in dirs:
        folder_line = f"[DIR]  {(prefix + os.sep + d).lstrip(os.sep)}" if prefix else f"[DIR]  {d}"
        lines.append(folder_line)

    for file in files:
        if Path(file).suffix:
            file_line = f"[FILE] {(prefix + os.sep + file).lstrip(os.sep)}" if prefix else f"[FILE] {file}"
            lines.append(file_line)

dump_path = main_folder / "dump.txt"
with open(dump_path, "w", encoding="utf-8") as f:
    f.write(f"Root: {main_folder}\n")
    f.write("=" * 60 + "\n")
    f.write("\n".join(lines))
    f.write("\n")

print(f"dump.txt created with {len(lines)} entries.")
