from .tables import create_row_documents
from .tables import detect_table_title
from .tables import table_to_markdown
from .vision import smart_image_to_text
from langchain_core.documents import Document
import fitz
import os
import pdfplumber


def load_pdf_with_ocr(pdf_path):

    docs = []

    pdf = fitz.open(pdf_path)

    pdf_plumber = pdfplumber.open(pdf_path)

    for page_num in range(len(pdf)):

        page = pdf[page_num]

        text = page.get_text().strip()

        images = page.get_images(full=True)

        has_images = len(images) > 0

        has_text = len(text.strip()) > 100

        print(
            f"Page {page_num+1}: "
            f"has_images={has_images} | "
            f"has_text={has_text} | "
            f"text_chars={len(text)}"
        )

        # =============================================
        # DECISION: How to process this page
        # =============================================

        if has_images:

            # -----------------------------------------
            # PAGE HAS IMAGES (flowchart, diagram etc.)
            # → Render full page → Vision LLM
            # Vision LLM handles both text and diagram
            # together, preserving their relationship
            # -----------------------------------------

            print(f"Page {page_num+1}: " f"Images detected → Full page to Vision LLM")

            pix = page.get_pixmap(matrix=fitz.Matrix(3, 3))  # 3x scale for quality

            image_path = f"temp_fullpage_{page_num}.png"

            pix.save(image_path)

            page_text = smart_image_to_text(image_path)

            os.remove(image_path)

            # Still run pdfplumber for tables on this page
            # because digital tables are more precisely
            # extracted by pdfplumber than Vision LLM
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

                print(
                    f"Page {page_num+1}: "
                    f"pdfplumber found {len(tables)} digital tables"
                )

            except Exception as e:

                print(f"Page {page_num+1}: " f"pdfplumber skipped: {e}")

        elif has_text:

            # -----------------------------------------
            # PURE TEXT PAGE (no images)
            # → Existing pipeline: get_text + pdfplumber
            # -----------------------------------------

            print(f"Page {page_num+1}: " f"Text only → existing pipeline")

            page_text = text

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

                print(f"Page {page_num+1}: " f"Tables Found = {len(tables)}")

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

            except Exception as e:

                print(f"Table extraction failed " f"on page {page_num+1}: {e}")

        else:

            # -----------------------------------------
            # SCANNED PAGE — no extractable text,
            # no embedded image objects
            # → Render full page → smart_image_to_text
            # Could be scanned text OR scanned diagram
            # smart_image_to_text classifies and routes
            # -----------------------------------------

            print(f"Page {page_num+1}: " f"Scanned page → smart_image_to_text")

            pix = page.get_pixmap(matrix=fitz.Matrix(3, 3))

            image_path = f"temp_fullpage_{page_num}.png"

            pix.save(image_path)

            page_text = smart_image_to_text(image_path)

            os.remove(image_path)

        print(f"Page {page_num+1}: " f"Final page_text chars = {len(page_text)}")

        docs.append(Document(page_content=page_text, metadata={"page": page_num}))

    pdf_plumber.close()

    return docs
