from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, UnidentifiedImageError
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from pptx.enum.shapes import MSO_SHAPE_TYPE
from .tables import table_documents
from .vision import smart_image_to_text
from docx import Document as DocxDocument
from langchain_core.documents import Document
from openpyxl import load_workbook

from pptx import Presentation
import os
import pandas as pd
import re
import textract


def _picture(data):
    try:
        image = Image.open(BytesIO(data))
    except UnidentifiedImageError:
        # Some Office files embed vector art with no raster fallback.
        print("Unsupported embedded picture format")
        return ""
    with TemporaryDirectory() as tmp, image:
        path = Path(tmp) / "picture.png"
        if image.mode in {"CMYK", "F", "I"}:
            image = image.convert("RGB")
        image.save(path, format="PNG")
        return smart_image_to_text(str(path))


def _word_parts(doc):
    yield doc._element.body, doc.part, False
    for rel in doc.part.rels.values():
        if not rel.is_external and rel.reltype.endswith(("/header", "/footer")):
            yield rel.target_part.element, rel.target_part, True


def load_docx(docx_path):
    doc = DocxDocument(docx_path)
    text = []
    for root, part, margin in _word_parts(doc):
        for node in root:
            if node.tag == qn("w:p"):
                line = Paragraph(node, doc).text.strip()
                if line:
                    text.append(line)
                for link in node.iter(qn("w:hyperlink")):
                    rid = link.get(qn("r:id"))
                    if rid in part.rels:
                        target = part.rels[rid].target_ref
                        if (
                            target.startswith(("https://", "http://"))
                            and target not in line
                        ):
                            text.append(target)
            elif node.tag == qn("w:tbl"):
                for row in node.findall(qn("w:tr")):
                    cells = [
                        " ".join(t.text or "" for t in cell.iter(qn("w:t")))
                        for cell in row.findall(qn("w:tc"))
                    ]
                    if any(cells):
                        text.append(" | ".join(cells))
            for drawing in node.iter(qn("w:drawing")):
                extent = drawing.find(".//" + qn("wp:extent"))
                # Word stores displayed size in English Metric Units.
                if (
                    margin
                    and text
                    and extent is not None
                    and int(extent.get("cx", "0")) <= 1828800
                    and int(extent.get("cy", "0")) <= 731520
                ):
                    continue
                for image in drawing.iter(qn("a:blip")):
                    rid = image.get(qn("r:embed"))
                    if rid and rid in part.related_parts:
                        text.append(_picture(part.related_parts[rid].blob))
    return [
        Document(
            page_content="\n".join(text), metadata={"source": docx_path, "page": 0}
        )
    ]


def load_xlsx(xlsx_path):

    workbook = load_workbook(xlsx_path, data_only=True)

    docs = []

    page_no = 0

    for sheet in workbook.worksheets:
        rows_text = []

        # CELL DATA EXTRACTION

        for row in sheet.iter_rows(values_only=True):
            row_values = []

            for cell in row:
                row_values.append(str(cell) if cell is not None else "")

            if any(v.strip() for v in row_values):
                rows_text.append(" | ".join(row_values))
        # PER-ROW DOCUMENTS FOR METADATA SEARCH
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
        # Include drawings anchored beyond the populated cells.
        for image in sheet._images:
            rows_text.append(_picture(image._data()))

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


def _shapes(container):
    for shape in container.shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _shapes(shape)
        else:
            yield shape


def _chart(chart):
    if chart.has_title:
        yield chart.chart_title.text_frame.text
    for plot in chart.plots:
        labels = [c.label for c in plot.categories]
        for series in plot.series:
            yield str(series.name or "")
            for i, value in enumerate(series.values):
                label = labels[i] if i < len(labels) else i + 1
                yield f"{label}: {value}"


def load_pptx(pptx_path):
    prs = Presentation(pptx_path)
    docs = []
    for slide_num, slide in enumerate(prs.slides):
        text, pictures = [], []
        for shape in _shapes(slide):
            if shape.has_text_frame and shape.text.strip():
                text.append(shape.text)
            if shape.has_table:
                for row in shape.table.rows:
                    text.append(" | ".join(cell.text for cell in row.cells))
            if shape.has_chart:
                try:
                    text.extend(_chart(shape.chart))
                except (ValueError, AttributeError, NotImplementedError, TypeError):
                    # Preserve cached chart labels and values for uncommon chart types.
                    for item in shape.chart._chartSpace.xpath(".//c:v"):
                        if item.text:
                            text.append(item.text)
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE or (
                shape.is_placeholder and hasattr(shape, "image")
            ):
                pictures.append(shape)
        for shape in pictures:
            margin = (
                shape.top + shape.height <= prs.slide_height * 0.15
                or shape.top >= prs.slide_height * 0.85
            )
            if (
                text
                and margin
                and shape.width <= prs.slide_width * 0.25
                and shape.height <= prs.slide_height * 0.10
            ):
                continue
            text.append(_picture(shape.image.blob))
        docs.append(
            Document(page_content="\n".join(text), metadata={"page": slide_num})
        )
    return docs
