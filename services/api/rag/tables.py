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


def index_grid(grid, page_num, table_id, source_file, sheet=None):
    """Store exact values, row provenance and merge anchors as scalar metadata."""
    import json

    if not grid.rows:
        return
    headers = grid.rows[0]
    for number, (row, position, origins) in enumerate(
        zip(grid.rows[1:], grid.positions, grid.origins, strict=True), 1
    ):
        meta = dict(
            page=page_num,
            source_file=source_file,
            type="table_row",
            table_id=table_id,
            table_title=grid.title,
            row_number=number,
            source_row=position,
        )
        if sheet:
            meta["sheet_name"] = sheet
        if position in grid.column_spans:
            meta["column_spans"] = json.dumps(grid.column_spans[position])
        if origins:
            meta["merge_origins"] = json.dumps(origins)
        fields = []
        for col, (header, value) in enumerate(zip(headers, row, strict=True)):
            meta[f"col_{col}_{header}"] = value
            if value:
                fields.append(f"{header}: {value}")
        nums = [
            float(n)
            for v in row
            for n in re.findall(r"-?\d+(?:\.\d+)?", v)
            if len(n) < 100
        ]
        if nums:
            meta.update(
                row_numeric_min=min(nums),
                row_numeric_max=max(nums),
                row_numeric_sum=sum(nums),
                row_numeric_count=len(nums),
            )
        table_documents.append(Document(page_content="\n".join(fields), metadata=meta))
