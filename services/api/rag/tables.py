from langchain_core.documents import Document
import re

table_documents = []


def detect_table_title(page_text, table_position):

    lines = page_text.split("\n")

    lines = [line.strip() for line in lines if line.strip()]

    table_titles = []

    for line in lines:

        if re.match(r"Table\s+\d+", line, re.IGNORECASE):

            table_titles.append(line)

    if table_position <= len(table_titles):

        return table_titles[table_position - 1]

    return f"Table {table_position}"


def table_to_markdown(table):

    if not table:
        return ""

    markdown = "\n[TABLE_START]\n\n"

    # Header row
    header = []

    for cell in table[0]:

        if cell is None:
            header.append("")
        else:
            header.append(str(cell).strip())

    markdown += "| " + " | ".join(header) + " |\n"

    markdown += "|" + "|".join(["---"] * len(header)) + "|\n"

    # Remaining rows

    for row in table[1:]:

        row_values = []

        for cell in row:

            if cell is None:
                row_values.append("")
            else:
                row_values.append(str(cell).strip())

        markdown += "| " + " | ".join(row_values) + " |\n"

    markdown += "\n[TABLE_END]\n"

    return markdown


def create_row_documents(
    table, page_num, table_id, table_title="Unknown Table", source_file="Unknown"
):

    global table_documents

    if not table or len(table) < 2:
        return

    headers = []

    for h in table[0]:

        if h is None:
            headers.append("Unknown")
        else:
            headers.append(str(h).strip())

    for row_idx, row in enumerate(table[1:], start=1):

        row_text_parts = []
        dynamic_metadata = {}

        for col_idx, cell in enumerate(row):

            header = headers[col_idx]

            value = ""

            if cell is not None:
                value = str(cell).strip()

            row_text_parts.append(f"{header}: {value}")

            clean_header = header.replace(" ", "_").replace("/", "_").replace("-", "_")

            dynamic_metadata[f"col_{col_idx}_{clean_header}"] = value

            # =========================
            # NUMERIC METADATA
            # =========================

            numeric_match = re.findall(r"-?\d+(?:\.\d+)?", value)

            if numeric_match:

                numbers = [float(x) for x in numeric_match]

                dynamic_metadata[f"num_{col_idx}_count"] = len(numbers)

                dynamic_metadata[f"num_{col_idx}_min"] = min(numbers)

                dynamic_metadata[f"num_{col_idx}_max"] = max(numbers)

                dynamic_metadata[f"num_{col_idx}_sum"] = sum(numbers)

                dynamic_metadata[f"num_{col_idx}_values"] = ",".join(map(str, numbers))

        row_text = "\n".join(row_text_parts)

        row_numbers = []

        for key, value in dynamic_metadata.items():

            if key.endswith("_values"):

                nums = value.split(",")

                for n in nums:

                    try:
                        row_numbers.append(float(n))
                    except:
                        pass

        metadata = {
            "page": page_num,
            "source_file": source_file,
            "type": "table_row",
            "table_id": table_id,
            "table_title": table_title,
            "row_number": row_idx,
            "row_numeric_count": len(row_numbers),
            "row_numeric_min": min(row_numbers) if row_numbers else None,
            "row_numeric_max": max(row_numbers) if row_numbers else None,
            "row_numeric_sum": sum(row_numbers) if row_numbers else None,
        }

        metadata.update(dynamic_metadata)

        table_documents.append(Document(page_content=row_text, metadata=metadata))
