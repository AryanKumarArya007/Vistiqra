"""Read spreadsheet display metadata separately from values used for answers."""

import base64
import re
from openpyxl.utils import get_column_letter
from openpyxl.styles.colors import COLOR_INDEX


def _color(color):
    if color is None:
        return None
    if color.type == "rgb":
        value = color.rgb
    elif color.type == "indexed" and 0 <= color.index < len(COLOR_INDEX):
        value = COLOR_INDEX[color.index]
    else:
        return None
    return "#" + value[-6:]


def _style(cell):
    font, fill, alignment = cell.font, cell.fill, cell.alignment
    style = dict(
        fontWeight=700 if font.bold else None,
        fontStyle="italic" if font.italic else None,
        color=_color(font.color),
        fontFamily=font.name,
        fontSize=f"{font.sz}pt" if font.sz else None,
        backgroundColor=_color(fill.fgColor) if fill.patternType == "solid" else None,
        textAlign=(
            alignment.horizontal
            if alignment.horizontal in ("left", "right", "center", "justify")
            else None
        ),
        verticalAlign=(
            alignment.vertical if alignment.vertical in ("top", "bottom") else "middle"
        ),
        whiteSpace="pre-wrap" if alignment.wrapText else "pre",
    )
    for side in ("left", "right", "top", "bottom"):
        edge = getattr(cell.border, side)
        if edge and edge.style:
            width = 2 if edge.style in ("medium", "thick", "double") else 1
            style["border" + side.title()] = (
                f"{width}px solid {_color(edge.color) or '#222'}"
            )
    return {k: v for k, v in style.items() if v is not None}


def _display(cell):
    v = cell.value
    if v is None:
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        fmt = cell.number_format.split(";")[0]
        pattern = re.search(r"[#,0]+(?:\.(0+))?(%)?", fmt)
        if pattern and fmt != "General" and "E+" not in fmt:
            currency = next((s for s in "$€£₹" if s in fmt), "")
            precision = len(pattern[1] or "")
            grouping = "," if "," in pattern[0] else ""
            kind = "%" if pattern[2] else "f"
            return currency + format(v, f"{grouping}.{min(precision,15)}{kind}")
    return str(v)


def sheet_layout(sheet):
    cells = [c for c in sheet._cells.values() if c.value is not None or c.has_style]
    right = max((c.column for c in cells), default=1)
    bottom = max((c.row for c in cells), default=1)
    merges = []
    for region in sheet.merged_cells.ranges:
        bottom = max(bottom, region.max_row)
        right = max(right, region.max_col)
        merges.append(
            [
                region.min_row - 1,
                region.min_col - 1,
                region.max_row - region.min_row + 1,
                region.max_col - region.min_col + 1,
            ]
        )
    if right * bottom > 4_000_000:
        from fastapi import HTTPException

        raise HTTPException(
            422, "Sheet layout is too large. Download the original workbook."
        )
    widths = []
    for j in range(1, right + 1):
        dim = sheet.column_dimensions.get(get_column_letter(j))
        widths.append(
            0
            if dim and dim.hidden
            else round((dim.width if dim and dim.width else 12) * 7 + 6)
        )
    heights = {
        i - 1: 0 if d.hidden else round(d.height * 4 / 3)
        for i, d in sheet.row_dimensions.items()
        if d.hidden or d.height
    }
    styles = {}
    ids = {}
    rows = [[""] * right for _ in range(bottom)]
    for c in cells:
        r, j = c.row - 1, c.column - 1
        rows[r][j] = _display(c)
        if c.has_style:
            if c.style_id not in styles:
                styles[c.style_id] = _style(c)
            ids[f"{r},{j}"] = c.style_id
    pictures = []
    for image in sheet._images:
        anchor = getattr(image.anchor, "_from", None)
        if anchor and image.format in ("png", "jpeg", "gif"):
            pictures.append(
                dict(
                    row=anchor.row,
                    col=anchor.col,
                    width=image.width,
                    height=image.height,
                    src=f"data:image/{image.format};base64,"
                    + base64.b64encode(image._data()).decode(),
                )
            )
    return dict(
        rows=rows,
        label=sheet.title,
        workbook=dict(
            widths=widths,
            heights=heights,
            styles=styles,
            ids=ids,
            merges=merges,
            pictures=pictures,
        ),
    )
