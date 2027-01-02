"""Bound resource use before dispatching documents to the original loaders."""

import io
import re
import zipfile
from pathlib import Path
import fitz
from PIL import Image
from defusedxml import ElementTree

IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
TEXT = {".txt", ".csv", ".json", ".xml", ".html"}


def upload_extension(name: str) -> str:
    # The display name never becomes a filesystem path.
    if not isinstance(name, str) or re.search(r"[/\\\x00-\x1f\x7f]", name):
        raise ValueError("Choose a file without a folder path or control characters.")
    ext = Path(name).suffix.lower()
    if ext not in IMAGES | TEXT | {".pdf", ".docx", ".xlsx", ".pptx"}:
        raise ValueError(
            "Use PDF, DOCX, XLSX, PPTX, text, CSV, HTML, XML, JSON or an image."
        )
    return ext


def pages(name: str, data: bytes) -> int:
    ext = upload_extension(name)
    if not data:
        raise ValueError("This file is empty.")
    if ext == ".pdf":
        with fitz.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or not len(doc) or len(doc) > 1000:
                raise ValueError("Use an unlocked PDF of up to 1,000 pages.")
            if any(p.rect.width * p.rect.height > 4_000_000 for p in doc):
                raise ValueError("PDF page dimensions are too large.")
            return len(doc)
    if ext in IMAGES:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 24_000_000:
                raise ValueError("Reduce image resolution.")
            frames = getattr(image, "n_frames", 1)
            image.verify()
            return frames
    if ext in TEXT:
        text = data.decode("utf-8-sig")
        if ext == ".xml":
            ElementTree.fromstring(data)
        if "\0" in text or not text.strip():
            raise ValueError("Use a readable UTF-8 text file.")
        return max(1, (len(text) + 2999) // 3000)
    if ext in {".docx", ".xlsx", ".pptx"}:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if (
                len(z.filelist) > 2000
                or sum(p.file_size for p in z.filelist) > 40_000_000
            ):
                raise ValueError("Office file expands beyond the processing limit.")
            if ext == ".docx":
                xml = ElementTree.fromstring(z.read("word/document.xml"))
                return max(1, (sum(len(t) for t in xml.itertext()) + 2999) // 3000)
            pattern = (
                r"xl/worksheets/sheet\d+.xml"
                if ext == ".xlsx"
                else r"ppt/slides/slide\d+.xml"
            )
            files = [f for f in z.namelist() if re.fullmatch(pattern, f)]
            if files:
                return len(files)
    raise ValueError("No readable slides or worksheets found.")
