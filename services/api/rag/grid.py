"""Normalize explicit cell spans without guessing missing values from nearby cells."""

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class Grid:
    title: str
    rows: list
    positions: list
    origins: list
    column_spans: dict = field(default_factory=dict)


def normalize(rows, spans=(), title="", offset=0, header_rows=0):
    """Spans are zero-based (row, column, height, width). Keep true blanks empty."""
    width = max(map(len, rows), default=0)
    if not width:
        return Grid(title, [], [], [])
    data = [
        [str(x).strip() if x is not None else "" for x in row]
        + [""] * (width - len(row))
        for row in rows
    ]
    if len(data) == 1:
        return Grid(title, data, [], [])
    origins = defaultdict(dict)
    column_spans = defaultdict(dict)
    for r, c, h, w in spans:
        if r < 0 or c < 0 or r + h > len(rows) or c + w > width:
            continue
        for i in range(r, r + h):
            if w > 1:
                column_spans[offset + i][c] = w
            for j in range(c, c + w):
                if not data[i][j] or data[i][j] == data[r][c]:
                    data[i][j] = data[r][c]
                    if i != r:
                        origins[i][j] = offset + r
    first = 0
    if len(data) >= 3 and width > 1 and len(set(data[0])) == 1 and data[0][0]:
        title = data[0][0]
        first = 1
    end = max(first + 1, header_rows)
    for r, c, h, w in sorted(spans):
        if first <= r < end and end < len(data) - 1:
            if h > 1 and r + h < len(data):
                end = max(end, r + h)
            if w > 1 and r + 1 < len(data) - 1 and any(data[r + 1][c : c + w]):
                end = max(end, r + 2)
    labels = []
    for j in range(width):
        parts = list(
            dict.fromkeys(" ".join(row[j].split()) for row in data[first:end] if row[j])
        )
        name = " / ".join(parts) or f"Column {j+1}"
        label = name
        n = 2
        while label.casefold() in labels:
            label = f"{name} ({n})"
            n += 1
        labels.append(label.casefold())
        data[first][j] = label
    header = data[first]
    ids = [i for i in range(end, len(data)) if any(data[i]) and data[i] != header]
    return Grid(
        title,
        [header] + [data[i] for i in ids],
        [offset + i for i in ids],
        [origins[i] for i in ids],
        dict(column_spans),
    )


def _segments(coords):
    start = last = None
    for i in sorted(set(coords)):
        if last is None or i > last + 1:
            if last is not None:
                yield start, last
            start = i
        last = i
    if last is not None:
        yield start, last


def _regions(points):
    # A blank band can separate stacked tables or independent column groups.
    pending = [points]
    while pending:
        block = pending.pop()
        for axis in (0, 1):
            bands = list(_segments(p[axis] for p in block))
            if len(bands) > 1:
                buckets = defaultdict(list)
                starts = {i: a for a, b in bands for i in range(a, b + 1)}
                for p in block:
                    buckets[starts[p[axis]]].append(p)
                pending.extend(buckets[a] for a, _ in reversed(bands))
                break
        else:
            if block:
                yield block


def _sheet_regions(sheet, values):
    """Respect adjacent named Excel tables, but ignore a style applied to a subrange."""
    from openpyxl.utils import range_boundaries

    remaining = set(values)
    ranges = [(name, range_boundaries(ref)) for name, ref in sheet.tables.items()]
    for name, (left, top, right, bottom) in ranges:
        # A partial table format inside an otherwise continuous data set
        # must not remove those rows from the enclosing table.
        if (
            left > 1
            and (top, left - 1) in values
            and not any(
                b == top and c == left - 1 and d == bottom for _, (a, b, c, d) in ranges
            )
        ) or (
            top > 1
            and (top - 1, left) in values
            and not any(
                a == left and c == right and d == top - 1 for _, (a, b, c, d) in ranges
            )
        ):
            continue
        points = [
            (r, c) for r, c in remaining if top <= r <= bottom and left <= c <= right
        ]
        if points and all((top, c) in values for c in range(left, right + 1)):
            remaining.difference_update(points)
            yield points, name
    for block in _regions(list(remaining)):
        yield block, None


def sheet_grids(sheet):
    # Sparse iteration avoids materializing entire rectangles of styled empty cells.
    values = {}
    for (r, c), cell in sheet._cells.items():
        value = cell.value
        if value is None or not str(value).strip():
            continue
        if isinstance(value, (float, int)) and "%" in cell.number_format:
            value = f"{value*100:.12g}%"
        values[r, c] = value
    merges = []
    for m in sheet.merged_cells.ranges:
        if (m.min_row, m.min_col) not in values:
            continue
        merges.append(m)
        for r, c in m.cells:
            values.setdefault((r, c), None)
    for points, table_name in _sheet_regions(sheet, values):
        rs, cs = zip(*points)
        top, bottom, left, right = min(rs), max(rs), min(cs), max(cs)
        rows = [
            [values.get((r, c)) for c in range(left, right + 1)]
            for r in range(top, bottom + 1)
        ]
        spans = [
            (
                m.min_row - top,
                m.min_col - left,
                m.max_row - m.min_row + 1,
                m.max_col - m.min_col + 1,
            )
            for m in merges
            if top <= m.min_row <= bottom and left <= m.min_col <= right
        ]
        title = table_name or sheet.title
        if len(rows) > 2 and sum(v is not None for v in rows[0]) == 1 and right > left:
            title = str(next(v for v in rows[0] if v is not None))
            rows = rows[1:]
            top += 1
            spans = [(r - 1, c, h, w) for r, c, h, w in spans if r > 0]
        yield normalize(rows, spans, title, top - 1)


def word_grid(table, title):
    # python-docx resolves both gridSpan and vMerge to the same anchor cell.
    rows = []
    anchors = {}
    headers = 0
    for i, row in enumerate(table.rows):
        cells = [""] * getattr(row, "grid_cols_before", 0)
        if (
            row._tr.xpath(
                "./w:trPr/w:tblHeader[not(@w:val) or @w:val='true' or @w:val='1' or @w:val='on']"
            )
            and headers == i
        ):
            headers += 1
        for cell in row.cells:
            j = len(cells)
            r, c, _, _ = anchors.setdefault(cell._tc, (i, j, 1, 1))
            anchors[cell._tc] = (r, c, i - r + 1, j - c + 1)
            cells.append(cell.text)
        rows.append(cells)
    spans = [v for v in anchors.values() if v[2:] != (1, 1)]
    return normalize(rows, spans, title, header_rows=headers)


def pdf_grid(table, title):
    # pdfplumber's None placeholders are ambiguous. Use actual cell boundaries.
    xs = sorted({x for x, _, _, _ in table.cells})
    ys = sorted({y for _, y, _, _ in table.cells})
    spans = []
    from bisect import bisect_left

    for x, y, right, bottom in table.cells:
        c, r = bisect_left(xs, x), bisect_left(ys, y)
        w, h = bisect_left(xs, right) - c, bisect_left(ys, bottom) - r
        if h > 1 or w > 1:
            spans.append((r, c, h, w))
    return normalize(table.extract(), spans, title)


def visual_grids(text):
    """Only accept complete, rectangular Markdown tables from visual extraction."""
    import re

    def cells(line):
        return [
            v.strip().replace(r"\|", "|")
            for v in re.split(r"(?<!\\)\|", line.strip()[1:-1])
        ]

    block = []
    for line in [*text.splitlines(), ""]:
        if line.strip().startswith("|") and line.strip().endswith("|"):
            block.append(cells(line))
            continue
        if (
            len(block) > 2
            and len(block[0]) > 1
            and all(block[0])
            and all(len(row) == len(block[0]) for row in block)
            and all(re.fullmatch(r":?-{3,}:?", v) for v in block[1])
            and not any(v in {"...", "…"} for row in block for v in row)
        ):
            yield normalize([block[0], *block[2:]], title="Scanned table")
        block = []


def slide_grid(table, title):
    rows = []
    spans = []
    for i, row in enumerate(table.rows):
        values = []
        for j, cell in enumerate(row.cells):
            if cell.is_merge_origin:
                spans.append((i, j, cell.span_height, cell.span_width))
            values.append("" if cell.is_spanned else cell.text)
        rows.append(values)
    return normalize(rows, spans, title)
