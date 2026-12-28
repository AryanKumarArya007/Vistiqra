from .tables import table_documents
from bs4 import BeautifulSoup
from langchain_core.documents import Document
import json
import os
import pandas as pd
import re
import xml.etree.ElementTree as ET


def load_txt(txt_path):

    with open(txt_path, "r", encoding="utf-8") as f:

        text = f.read()

    return [Document(page_content=text, metadata={"source": txt_path, "page": 0})]


def load_csv(csv_path):
    """
    Loads a CSV in three ways simultaneously:
    1. Row-level Documents — one per data row, with Header:Value text
       and numeric metadata, fed into create_row_documents equivalent.
    2. Row-batch Documents — rows grouped in batches of ROW_BATCH_SIZE,
       so the splitter never cuts across a row boundary.
    3. Returns the batch documents for the main chunk pipeline;
       row documents go into table_documents (like PDF tables do).
    """

    ROW_BATCH_SIZE = 50  # rows per Document; tune this freely

    df = pd.read_csv(csv_path, dtype=str).fillna("")

    filename = os.path.basename(csv_path)
    headers = list(df.columns)
    docs = []
    page_no = 0

    # ── 1. Per-row Documents (go into table_documents for metadata search) ──
    for row_idx, row in df.iterrows():

        row_parts = []
        dynamic_meta = {}

        for col_idx, col in enumerate(headers):

            value = str(row[col]).strip()
            row_parts.append(f"{col}: {value}")

            clean_col = col.replace(" ", "_").replace("/", "_").replace("-", "_")
            dynamic_meta[f"col_{col_idx}_{clean_col}"] = value

            numeric_match = re.findall(r"-?\d+(?:\.\d+)?", value)
            if numeric_match:
                numbers = [float(x) for x in numeric_match]
                dynamic_meta[f"num_{col_idx}_count"] = len(numbers)
                dynamic_meta[f"num_{col_idx}_min"] = min(numbers)
                dynamic_meta[f"num_{col_idx}_max"] = max(numbers)
                dynamic_meta[f"num_{col_idx}_sum"] = sum(numbers)
                dynamic_meta[f"num_{col_idx}_values"] = ",".join(map(str, numbers))

        row_numbers = []
        for key, val in dynamic_meta.items():
            if key.endswith("_values"):
                for n in val.split(","):
                    try:
                        row_numbers.append(float(n))
                    except ValueError:
                        pass

        row_meta = {
            "page": 0,
            "source_file": filename,
            "type": "table_row",
            "table_id": 1,
            "table_title": filename,
            "row_number": int(row_idx) + 1,
            "row_numeric_count": len(row_numbers),
            "row_numeric_min": min(row_numbers) if row_numbers else None,
            "row_numeric_max": max(row_numbers) if row_numbers else None,
            "row_numeric_sum": sum(row_numbers) if row_numbers else None,
        }
        row_meta.update(dynamic_meta)

        table_documents.append(
            Document(page_content="\n".join(row_parts), metadata=row_meta)
        )

    # ── 2. Batch Documents (go into the main chunk pipeline) ──
    total_rows = len(df)

    for batch_start in range(0, total_rows, ROW_BATCH_SIZE):

        batch_df = df.iloc[batch_start : batch_start + ROW_BATCH_SIZE]

        # Header row repeated in each batch so every chunk is self-contained
        lines = [" | ".join(headers)]
        for _, row in batch_df.iterrows():
            lines.append(" | ".join(str(row[col]) for col in headers))

        batch_text = "\n".join(lines)

        docs.append(
            Document(
                page_content=batch_text,
                metadata={
                    "source": csv_path,
                    "source_file": filename,
                    "page": page_no,
                    "csv_batch_start_row": batch_start + 1,
                    "csv_batch_end_row": min(batch_start + ROW_BATCH_SIZE, total_rows),
                },
            )
        )
        page_no += 1

    print(
        f"  [CSV] {filename}: {total_rows} rows → "
        f"{len(docs)} batch docs + {total_rows} row docs"
    )

    return docs


def load_html(html_path):

    with open(html_path, "r", encoding="utf-8") as f:

        soup = BeautifulSoup(f, "html.parser")

    text = soup.get_text(separator="\n")

    return [Document(page_content=text, metadata={"source": html_path, "page": 0})]


def load_xml(xml_path):

    tree = ET.parse(xml_path)

    root = tree.getroot()

    text = ET.tostring(root, encoding="unicode")

    return [Document(page_content=text, metadata={"source": xml_path, "page": 0})]


def load_json(json_path):

    with open(json_path, "r", encoding="utf-8") as f:

        data = json.load(f)

    text = json.dumps(data, indent=2)

    return [Document(page_content=text, metadata={"source": json_path, "page": 0})]
