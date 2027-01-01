"""Read an authorized upload without starting the RAG worker or writing previews."""

import csv
import io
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


def render_preview(data, name, page):
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            sheet = pdf[_page(page, len(pdf))]
            scale = min(3, 2200 / max(sheet.rect.width, sheet.rect.height))
            bitmap = sheet.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            return Response(bitmap.tobytes("png"), media_type="image/png")
    stream = io.BytesIO(data)
    if ext in IMAGES:
        with Image.open(stream) as image:
            image.seek(_page(page, getattr(image, "n_frames", 1)))
            image.thumbnail((2500, 2500))
            output = io.BytesIO()
            ImageOps.exif_transpose(image).convert("RGBA").save(output, "PNG")
            return Response(output.getvalue(), media_type="image/png")
    if ext == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
        try:
            sheet = book.worksheets[_page(page, len(book.worksheets))]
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

        text = BeautifulSoup(text, "html.parser").get_text("\n", strip=True)
    return JSONResponse(dict(text=text))
