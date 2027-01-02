from .tables import index_grid
from .grid import pdf_grid, visual_grids
from .progress import report
from .tables import detect_table_title
from .tables import table_to_markdown
from .vision import smart_image_to_text
from langchain_core.documents import Document
import fitz
import os
import pdfplumber
from contextlib import ExitStack


from .page_queue import CroppedImage, ordered_pages


def _decorative(rect, bounds):
    # Use displayed size, never the resolution of an embedded logo.
    margin = (
        rect.y1 <= bounds.y0 + 0.15 * bounds.height
        or rect.y0 >= bounds.y1 - 0.15 * bounds.height
    )
    return (
        margin
        and rect.get_area() <= 0.025 * bounds.get_area()
        and rect.width <= bounds.width * 0.35
        and rect.height <= bounds.height * 0.12
    )


def _visual_region(page, text, drawings=None):
    bounds = page.rect * page.derotation_matrix
    images = [fitz.Rect(info["bbox"]) & bounds for info in page.get_image_info()]
    images = [rect for rect in images if not rect.is_empty]
    if (
        "\ufffd" in text
        or "(cid:" in text
        or sum("\ue000" <= c <= "\uf8ff" for c in text) > max(2, len(text) // 20)
    ):
        return page.rect
    figures = [r for r in images if not text or not _decorative(r, bounds)]
    if not figures and sum(r.get_area() for r in images) > 0.04 * bounds.get_area():
        return page.rect
    if len(figures) > 1 or (figures and not text):
        return page.rect
    # Ignore rules and ordinary table borders. Look for vector charts,
    # curves, arrows and groups of boxes even on text-rich pages.
    boxes = []
    if drawings is None:
        drawings = page.get_drawings()
    for path in drawings:
        rect = path["rect"]
        if text and _decorative(rect, bounds):
            continue
        for item in path["items"]:
            if item[0] == "l":
                a, b = item[1:3]
                if abs(a.x - b.x) > 1 and abs(a.y - b.y) > 1:
                    return page.rect
            elif item[0] == "re":
                box = item[1]
                if (
                    min(box.width, box.height) > 3
                    and box.get_area() < 0.95 * bounds.get_area()
                ):
                    # Broad, shallow fills behind headings and table rows.
                    if (
                        text
                        and box.width >= 0.7 * bounds.width
                        and box.height <= 0.09 * bounds.height
                    ):
                        continue
                    boxes.append(box)
            elif max(rect.width, rect.height) > 3:
                return page.rect
    if len(boxes) >= 2:
        return page.rect
    if not text and (boxes or page.get_contents()):
        return page.rect
    if not figures:
        return None
    # Preserve the entire scene for scans, overlays, annotations and connectors.
    figure = figures[0]
    if (
        figure.get_area() > bounds.get_area() * 0.65
        or drawings
        or page.first_annot is not None
        or page.rotation
    ):
        return page.rect
    padded = (figure + (-6, -6, 6, 6)) & bounds
    if any(padded.intersects(fitz.Rect(word[:4])) for word in page.get_text("words")):
        return page.rect
    return padded


def _render(pdf, table_pages):
    # PyMuPDF handles are never accessed from a page worker thread.
    from .metrics import event

    for number, page in enumerate(pdf):
        text = page.get_text().strip()
        drawings = page.get_drawings()
        # The table extractor uses ruled borders only. Plain prose has no grid.
        if text and drawings:
            table_pages.add(number)
        clip = _visual_region(page, text, drawings)
        png = None
        cropped = clip is not None and clip != page.rect
        if clip is not None:
            pix = page.get_pixmap(matrix=fitz.Matrix(3, 3), clip=clip)
            png = pix.tobytes("png")
            if cropped:
                w, h = page.rect.width * 3, page.rect.height * 3
                png = CroppedImage(
                    png, (pix.x / w, pix.y / h, pix.width / w, pix.height / h)
                )
        event("pdf_route", page=number + 1, visual=clip is not None, cropped=cropped)
        yield number, text, clip is not None, png


def load_pdf_with_ocr(pdf_path):
    docs = []
    table_pages = set()
    pdf_plumber = None
    with fitz.open(pdf_path) as pdf, ExitStack() as stack:
        report(f"Reading {os.path.basename(pdf_path)} (1/{len(pdf)})")
        for page_num, text, images, page_text in ordered_pages(
            _render(pdf, table_pages), smart_image_to_text
        ):
            # Preserve table discovery order even when later pages finish first.
            if images and text and "\ufffd" not in text and "(cid:" not in text:
                # Native numbers, names and links remain authoritative on mixed pages.
                if " ".join(text.split()) != " ".join(page_text.split()):
                    page_text = text + "\n\n" + page_text
            native_tables = 0
            if page_num in table_pages:
                plumber_page = None
                try:
                    if pdf_plumber is None:
                        pdf_plumber = stack.enter_context(pdfplumber.open(pdf_path))
                    plumber_page = pdf_plumber.pages[page_num]

                    tables = plumber_page.find_tables(
                        table_settings={
                            "vertical_strategy": "lines",
                            "horizontal_strategy": "lines",
                            "snap_tolerance": 3,
                            "join_tolerance": 3,
                            "edge_min_length": 3,
                            "min_words_vertical": 1,
                            "min_words_horizontal": 1,
                            "intersection_tolerance": 3,
                        }
                    )

                    for table_idx, table in enumerate(tables):
                        table_title = detect_table_title(text, table_idx + 1)

                        grid = pdf_grid(table, table_title)
                        index_grid(
                            grid,
                            page_num + 1,
                            table_idx + 1,
                            os.path.basename(pdf_path),
                        )
                        native_tables += 1
                        markdown_table = table_to_markdown(grid.rows)

                        if markdown_table.strip():
                            page_text += "\n\n" + markdown_table

                except Exception as exc:
                    print(f"Table extraction failed on page {page_num+1}: {exc}")
                finally:
                    if plumber_page is not None:
                        plumber_page.close()
            if not native_tables and images and "[VISION ANALYSIS -" in page_text:
                visual_text = page_text.split("[VISION ANALYSIS -", 1)[1]
                for i, grid in enumerate(visual_grids(visual_text), 1):
                    index_grid(grid, page_num + 1, i, os.path.basename(pdf_path))
            docs.append(Document(page_content=page_text, metadata={"page": page_num}))
            report(f"Processed {os.path.basename(pdf_path)} ({page_num+1}/{len(pdf)})")
    return docs
