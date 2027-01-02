from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, UnidentifiedImageError
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from pptx.enum.shapes import MSO_SHAPE_TYPE
from .tables import table_documents, index_grid
from .grid import sheet_grids, word_grid, visual_grids, slide_grid
from docx.table import Table as WordTable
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


def load_docx(docx_path, *, native_only=False):
    doc = DocxDocument(docx_path)
    text = []
    table_id = 0
    for root, part, margin in _word_parts(doc):
        heading = ""
        for node in root:
            if node.tag == qn("w:p"):
                paragraph = Paragraph(node, doc)
                line = paragraph.text.strip()
                if line and (
                    paragraph.style
                    and paragraph.style.name.lower().startswith(("heading", "caption"))
                    or re.match(r"^\d+[.)]\s+", line)
                ):
                    heading = line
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
                table_id += 1
                title = heading or (
                    text[-1]
                    if text and len(text[-1]) < 100 and "|" not in text[-1]
                    else f"Table {table_id}"
                )
                heading = ""
                grid = word_grid(WordTable(node, doc), title)
                index_grid(grid, 1, table_id, os.path.basename(docx_path))
                if grid.title != title:
                    text.append(grid.title)
                text.extend(" | ".join(row) for row in grid.rows)
            if native_only:
                continue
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
                        result = _picture(part.related_parts[rid].blob)
                        text.append(result)
                        for grid in visual_grids(result):
                            table_id += 1
                            index_grid(grid, 1, table_id, os.path.basename(docx_path))
    return [
        Document(
            page_content="\n".join(text),
            metadata={"source": docx_path, "page": 0, "native_grid_version": 2},
        )
    ]


def load_xlsx(xlsx_path):

    workbook = load_workbook(xlsx_path, data_only=True)

    docs = []

    for page_no, sheet in enumerate(workbook.worksheets):
        rows_text = []
        for table_id, grid in enumerate(sheet_grids(sheet), 1):
            index_grid(
                grid, page_no, table_id, os.path.basename(xlsx_path), sheet.title
            )
            if grid.title != sheet.title:
                rows_text.append(grid.title)
            rows_text.extend(" | ".join(row) for row in grid.rows)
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

    workbook.close()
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


def load_pptx(pptx_path, *, native_only=False):
    prs = Presentation(pptx_path)
    docs = []
    for slide_num, slide in enumerate(prs.slides):
        text, pictures = [], []
        table_id = 0
        for shape in _shapes(slide):
            if shape.has_text_frame and shape.text.strip():
                text.append(shape.text)
            if shape.has_table:
                table_id += 1
                title = slide.shapes.title
                grid = slide_grid(
                    shape.table,
                    title.text if title is not None else f"Table {table_id}",
                )
                index_grid(grid, slide_num + 1, table_id, os.path.basename(pptx_path))
                text.extend(" | ".join(row) for row in grid.rows)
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
        for shape in [] if native_only else pictures:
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
            Document(
                page_content="\n".join(text),
                metadata={"page": slide_num, "native_grid_version": 2},
            )
        )
    return docs
