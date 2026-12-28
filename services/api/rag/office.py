from .tables import table_documents
from .vision import smart_image_to_text
from docx import Document as DocxDocument
from langchain_core.documents import Document
from openpyxl import load_workbook
from openpyxl_image_loader import SheetImageLoader
from pptx import Presentation
import os
import pandas as pd
import re
import textract


def load_docx(docx_path):

    doc = DocxDocument(docx_path)

    text = []

    # paragraphs
    for para in doc.paragraphs:

        if para.text.strip():

            text.append(para.text)

    # tables
    for table in doc.tables:

        for row in table.rows:

            row_text = []

            for cell in row.cells:

                if cell.text.strip():

                    row_text.append(cell.text.strip())

            if row_text:

                text.append(" | ".join(row_text))

    # =====================================
    # IMAGE OCR
    # =====================================

    for rel in doc.part.rels.values():

        try:

            if "image" not in rel.target_ref:
                continue

            image_bytes = rel.target_part.blob

            image_path = f"temp_docx_img_" f"{hash(rel.target_ref)}.png"

            with open(image_path, "wb") as f:

                f.write(image_bytes)

            smart_text = smart_image_to_text(image_path)

            if smart_text.strip():
                text.append("\n[DOCX IMAGE CONTENT]\n" + smart_text)

            os.remove(image_path)

        except Exception as e:

            print(f"DOCX image OCR failed: {e}")

    full_text = "\n".join(text)

    return [Document(page_content=full_text, metadata={"source": docx_path, "page": 0})]


def load_xlsx(xlsx_path):

    workbook = load_workbook(xlsx_path, data_only=True)

    docs = []

    page_no = 0

    for sheet in workbook.worksheets:

        rows_text = []

        # =====================================
        # CELL DATA EXTRACTION
        # =====================================

        for row in sheet.iter_rows(values_only=True):

            row_values = []

            for cell in row:
                row_values.append(str(cell) if cell is not None else "")

            if any(v.strip() for v in row_values):
                rows_text.append(" | ".join(row_values))
        # =====================================
        # PER-ROW DOCUMENTS FOR METADATA SEARCH
        # =====================================
        # Mirrors what create_row_documents() does for PDF tables.
        # First row is treated as the header row.

        all_rows = list(sheet.iter_rows(values_only=True))

        if len(all_rows) >= 2:

            headers = [
                str(h).strip() if h is not None else f"Col{i}"
                for i, h in enumerate(all_rows[0])
            ]

            for row_idx, row in enumerate(all_rows[1:], start=1):

                row_text_parts = []
                dynamic_metadata = {}

                for col_idx, cell in enumerate(row):

                    header = (
                        headers[col_idx] if col_idx < len(headers) else f"Col{col_idx}"
                    )
                    value = str(cell).strip() if cell is not None else ""

                    row_text_parts.append(f"{header}: {value}")

                    clean_header = (
                        header.replace(" ", "_").replace("/", "_").replace("-", "_")
                    )
                    dynamic_metadata[f"col_{col_idx}_{clean_header}"] = value

                    numeric_match = re.findall(r"-?\d+(?:\.\d+)?", value)
                    if numeric_match:
                        numbers = [float(x) for x in numeric_match]
                        dynamic_metadata[f"num_{col_idx}_count"] = len(numbers)
                        dynamic_metadata[f"num_{col_idx}_min"] = min(numbers)
                        dynamic_metadata[f"num_{col_idx}_max"] = max(numbers)
                        dynamic_metadata[f"num_{col_idx}_sum"] = sum(numbers)
                        dynamic_metadata[f"num_{col_idx}_values"] = ",".join(
                            map(str, numbers)
                        )

                row_numbers = []
                for key, val in dynamic_metadata.items():
                    if key.endswith("_values"):
                        for n in val.split(","):
                            try:
                                row_numbers.append(float(n))
                            except ValueError:
                                pass

                row_meta = {
                    "page": page_no,
                    "source_file": os.path.basename(xlsx_path),
                    "sheet_name": sheet.title,
                    "type": "table_row",
                    "table_id": page_no + 1,
                    "table_title": sheet.title,
                    "row_number": row_idx,
                    "row_numeric_count": len(row_numbers),
                    "row_numeric_min": min(row_numbers) if row_numbers else None,
                    "row_numeric_max": max(row_numbers) if row_numbers else None,
                    "row_numeric_sum": sum(row_numbers) if row_numbers else None,
                }
                row_meta.update(dynamic_metadata)

                table_documents.append(
                    Document(page_content="\n".join(row_text_parts), metadata=row_meta)
                )
        # =====================================
        # IMAGE OCR
        # =====================================

        try:

            image_loader = SheetImageLoader(sheet)

            for row in range(1, sheet.max_row + 1):

                for col in range(1, sheet.max_column + 1):

                    cell_ref = sheet.cell(row=row, column=col).coordinate

                    if image_loader.image_in(cell_ref):

                        image = image_loader.get(cell_ref)

                        image_path = f"xlsx_" f"{sheet.title}_" f"{cell_ref}.png"

                        image.save(image_path)

                        smart_text = smart_image_to_text(image_path)

                        if smart_text.strip():
                            rows_text.append("\n[XLSX IMAGE CONTENT]\n" + smart_text)

                        os.remove(image_path)

        except Exception as e:

            print(f"XLSX image OCR error: {e}")

        sheet_text = "\n".join(rows_text)

        docs.append(
            Document(
                page_content=sheet_text,
                metadata={
                    "sheet": sheet.title,
                    "sheet_name": sheet.title,
                    "page": page_no,
                },
            )
        )

        page_no += 1

    return docs


def load_xls(xls_path):

    df_dict = pd.read_excel(xls_path, sheet_name=None, engine="xlrd")

    docs = []
    page_no = 0

    print(
        f"  [load_xls] Warning: images/charts in "
        f"{os.path.basename(xls_path)} are not "
        f"extractable via xlrd. Resave as .xlsx for full support."
    )

    for sheet_name, df in df_dict.items():

        df = df.fillna("")
        headers = list(df.columns)

        # ── Batch Document (main chunk pipeline) ──
        lines = [" | ".join(str(h) for h in headers)]
        for _, row in df.iterrows():
            lines.append(
                " | ".join(str(row[col]) if row[col] != "" else "" for col in headers)
            )

        docs.append(
            Document(
                page_content="\n".join(lines),
                metadata={
                    "sheet": sheet_name,
                    "sheet_name": sheet_name,
                    "page": page_no,
                },
            )
        )

        # ── Per-row Documents (metadata search) ──
        for row_idx, (_, row) in enumerate(df.iterrows(), start=1):

            row_text_parts = []
            dynamic_metadata = {}

            for col_idx, col in enumerate(headers):

                value = str(row[col]).strip()
                row_text_parts.append(f"{col}: {value}")

                clean_col = (
                    str(col).replace(" ", "_").replace("/", "_").replace("-", "_")
                )
                dynamic_metadata[f"col_{col_idx}_{clean_col}"] = value

                numeric_match = re.findall(r"-?\d+(?:\.\d+)?", value)
                if numeric_match:
                    numbers = [float(x) for x in numeric_match]
                    dynamic_metadata[f"num_{col_idx}_count"] = len(numbers)
                    dynamic_metadata[f"num_{col_idx}_min"] = min(numbers)
                    dynamic_metadata[f"num_{col_idx}_max"] = max(numbers)
                    dynamic_metadata[f"num_{col_idx}_sum"] = sum(numbers)
                    dynamic_metadata[f"num_{col_idx}_values"] = ",".join(
                        map(str, numbers)
                    )

            row_numbers = []
            for key, val in dynamic_metadata.items():
                if key.endswith("_values"):
                    for n in val.split(","):
                        try:
                            row_numbers.append(float(n))
                        except ValueError:
                            pass

            row_meta = {
                "page": page_no,
                "source_file": os.path.basename(xls_path),
                "sheet_name": sheet_name,
                "type": "table_row",
                "table_id": page_no + 1,
                "table_title": sheet_name,
                "row_number": row_idx,
                "row_numeric_count": len(row_numbers),
                "row_numeric_min": min(row_numbers) if row_numbers else None,
                "row_numeric_max": max(row_numbers) if row_numbers else None,
                "row_numeric_sum": sum(row_numbers) if row_numbers else None,
            }
            row_meta.update(dynamic_metadata)

            table_documents.append(
                Document(page_content="\n".join(row_text_parts), metadata=row_meta)
            )

        page_no += 1

    return docs


def load_doc(doc_path):

    text = textract.process(doc_path).decode("utf-8")

    return [Document(page_content=text, metadata={"source": doc_path, "page": 0})]


def load_pptx(pptx_path):

    prs = Presentation(pptx_path)

    docs = []

    for slide_num, slide in enumerate(prs.slides):

        slide_text = []

        for shape in slide.shapes:

            # ==========================
            # NORMAL TEXT
            # ==========================

            if hasattr(shape, "text"):

                if shape.text.strip():

                    slide_text.append(shape.text)

            # ==========================
            # IMAGE OCR
            # ==========================

            try:

                if shape.shape_type == 13:

                    image = shape.image

                    image_path = f"ppt_slide_" f"{slide_num}_" f"{id(shape)}.png"

                    with open(image_path, "wb") as f:

                        f.write(image.blob)

                    smart_text = smart_image_to_text(image_path)

                    if smart_text.strip():
                        slide_text.append("\n[PPT IMAGE CONTENT]\n" + smart_text)

                    os.remove(image_path)

            except Exception as e:

                print(f"PPT OCR failed " f"on slide " f"{slide_num+1}: {e}")

        docs.append(
            Document(page_content="\n".join(slide_text), metadata={"page": slide_num})
        )

    return docs
