import fitz
import json
from pathlib import Path

script_dir  = Path(__file__).parent
with open(script_dir / "folder.json", "r", encoding="utf-8") as f:
    base_folder = Path("\\\\?\\" + json.load(f)["folder"])

for pdf in base_folder.rglob("*.pdf"):
    try:
        doc      = fitz.open(str(pdf))
        has_text = any(page.get_text().strip() for page in doc)
        doc.close()

        if not has_text:
            print(f"SIN OCR  | {pdf.name}")
            continue

        if pdf.stem.endswith("_ocr"):
            print(f"YA _OCR  | {pdf.name}")
            continue

        new_name = pdf.stem + "_ocr" + pdf.suffix
        new_path = pdf.with_name(new_name)
        n = 1
        while new_path.exists():
            new_path = pdf.with_name(f"{pdf.stem}_ocr_{n}{pdf.suffix}")
            n += 1

        pdf.rename(new_path)
        print(f"RENOMBRADO | {pdf.name} → {new_path.name}")

    except Exception as e:
        print(f"ERROR    | {pdf.name} | {e}")
