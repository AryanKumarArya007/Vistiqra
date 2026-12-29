from .tables import create_row_documents
from .progress import report
from .tables import detect_table_title
from .tables import table_to_markdown
from .vision import smart_image_to_text
from langchain_core.documents import Document
import fitz
import os
import pdfplumber


from .page_queue import ordered_pages


def _render(pdf):
    # PyMuPDF handles are never accessed from a page worker thread.
    for number, page in enumerate(pdf):
        text = page.get_text().strip()
        images = bool(page.get_images(full=True))
        png = None
        if images or len(text) <= 100:
            png = page.get_pixmap(matrix=fitz.Matrix(3, 3)).tobytes("png")
        yield number, text, images, png


def load_pdf_with_ocr(pdf_path):
    docs = []
    with fitz.open(pdf_path) as pdf, pdfplumber.open(pdf_path) as pdf_plumber:
        report(f"Reading {os.path.basename(pdf_path)} (1/{len(pdf)})")
        for page_num, text, images, page_text in ordered_pages(
            _render(pdf), smart_image_to_text
        ):
            # Preserve table discovery order even when later pages finish first.
            if images or len(text) > 100:
                try:
                    plumber_page = pdf_plumber.pages[page_num]

                    tables = plumber_page.extract_tables(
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

                        create_row_documents(
                            table,
                            page_num + 1,
                            table_idx + 1,
                            table_title,
                            os.path.basename(pdf_path),
                        )

                        markdown_table = table_to_markdown(table)

                        if markdown_table.strip():
                            page_text += "\n\n" + markdown_table

                except Exception as exc:
                    print(f"Table extraction failed on page {page_num+1}: {exc}")
            docs.append(Document(page_content=page_text, metadata={"page": page_num}))
            report(f"Processed {os.path.basename(pdf_path)} ({page_num+1}/{len(pdf)})")
    return docs
