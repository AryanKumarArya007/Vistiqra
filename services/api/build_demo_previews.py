"""Pre-render public demo pages so citation jumps also work without the API."""

import json
from pathlib import Path

import fitz
from preview import pdf_layout

root = Path(__file__).resolve().parents[2] / "apps/web/public/demo"
for file in root.glob("*.pdf"):
    folder = root.parent / "demo-pages" / file.name
    folder.mkdir(exist_ok=True, parents=True)
    with fitz.open(file) as pdf:
        for i, page in enumerate(pdf, 1):
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            (folder / f"{i}.jpg").write_bytes(pix.tobytes("jpg", jpg_quality=88))
            (folder / f"{i}.json").write_text(
                json.dumps(pdf_layout(page), separators=(",", ":")), "utf8"
            )
