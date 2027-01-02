"""Read an authorized upload without starting the RAG worker or writing previews."""

import csv
import base64
import io
import json
from pathlib import Path
import fitz
from fastapi import HTTPException, Response
from fastapi.responses import JSONResponse
from PIL import Image, ImageOps
from uploads import IMAGES


def _page(number, count):
    if not 1 <= number <= count:
        raise HTTPException(404, "This page is unavailable.")
    return number - 1


def pdf_layout(sheet):
    """Word rectangles in percentages of the displayed, rotated PDF page."""
    words = []
    rect = sheet.rect
    for x0, y0, x1, y1, text, *_ in sheet.get_text("words"):
        box = fitz.Rect(x0, y0, x1, y1) * sheet.rotation_matrix
        words.append(
            [
                text,
                round(100 * box.x0 / rect.width, 4),
                round(100 * box.y0 / rect.height, 4),
                round(100 * box.width / rect.width, 4),
                round(100 * box.height / rect.height, 4),
            ]
        )
    return words


def cached_layout(path, page):
    folder = path.parent.parent / "shared"
    for layout in folder.glob(f"*/pages/{path.name[:16]}/layout-{page}.json"):
        try:
            return json.loads(layout.read_text("utf8"))
        except (OSError, ValueError):
            continue
    return []


def render_preview(data, name, page, *, layout=False, ocr=None):
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            sheet = pdf[_page(page, len(pdf))]
            scale = min(3, 2200 / max(sheet.rect.width, sheet.rect.height))
            bitmap = sheet.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            if layout:
                encoded = base64.b64encode(
                    bitmap.tobytes("jpg", jpg_quality=90)
                ).decode()
                return JSONResponse(
                    dict(
                        image="data:image/jpeg;base64," + encoded,
                        words=pdf_layout(sheet) + (ocr or []),
                    )
                )
            return Response(bitmap.tobytes("png"), media_type="image/png")
    stream = io.BytesIO(data)
    if ext in IMAGES:
        with Image.open(stream) as image:
            image.seek(_page(page, getattr(image, "n_frames", 1)))
            image.thumbnail((2500, 2500))
            output = io.BytesIO()
            ImageOps.exif_transpose(image).convert("RGBA").save(output, "PNG")
            if layout and ocr:
                return JSONResponse(
                    dict(
                        image="data:image/png;base64,"
                        + base64.b64encode(output.getvalue()).decode(),
                        words=ocr,
                    )
                )
            return Response(output.getvalue(), media_type="image/png")
    if ext == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(
            stream, read_only=not layout, data_only=True, keep_links=False
        )
        try:
            sheet = book.worksheets[_page(page, len(book.worksheets))]
            if layout:
                from sheet_preview import sheet_layout

                return JSONResponse(sheet_layout(sheet))
            rows = [
                ["" if v is None else str(v) for v in row]
                for row in sheet.iter_rows(values_only=True)
            ]
            return JSONResponse(dict(label=sheet.title, rows=rows))
        finally:
            book.close()
    if ext == ".pptx":
        from pptx import Presentation

        slides = Presentation(stream).slides
        slide = slides[_page(page, len(slides))]
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text)
            elif shape.has_table:
                parts.extend(
                    " | ".join(c.text for c in row.cells) for row in shape.table.rows
                )
        return JSONResponse(dict(text="\n\n".join(parts)))
    if ext == ".csv":
        from rag.csv_layout import ROW_BATCH_SIZE

        rows = [r for r in csv.reader(io.StringIO(data.decode("utf-8-sig"))) if r]
        start = (
            _page(page, max(1, (len(rows) - 2) // ROW_BATCH_SIZE + 1)) * ROW_BATCH_SIZE
        )
        return JSONResponse(dict(rows=rows, start=start))
    _page(page, 1)
    if ext == ".docx":
        from docx import Document

        doc = Document(stream)
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            parts.extend(" | ".join(c.text for c in row.cells) for row in table.rows)
        return JSONResponse(dict(text="\n".join(parts)))
    text = data.decode("utf-8-sig")
    if ext == ".html":
        from bs4 import BeautifulSoup

        tree = BeautifulSoup(text, "html.parser")
        if layout:
            for node in tree.find_all(
                [
                    "script",
                    "iframe",
                    "frame",
                    "object",
                    "embed",
                    "meta",
                    "base",
                    "link",
                    "form",
                ]
            ):
                node.decompose()
            for node in tree.find_all(True):
                for attr in list(node.attrs):
                    if attr.startswith("on") or attr in (
                        "href",
                        "action",
                        "srcdoc",
                        "target",
                        "formaction",
                        "ping",
                        "xlink:href",
                    ):
                        del node.attrs[attr]
            return JSONResponse(dict(html=str(tree), text=text))
        text = tree.get_text("\n", strip=True)
    return JSONResponse(dict(text=text))
