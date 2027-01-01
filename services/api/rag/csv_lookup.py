"""Answer unambiguous category lists and counts from every indexed CSV row."""

import re

from .citations import references, render
from .listed_table import _cell, _cells


def _normal(text):
    return " ".join(str(text).casefold().replace("_", " ").split())


_REQUEST = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?"
    r"(?P<action>list|show|give|name|tell|which|who are|count|how many|number of|all) "
    r"(?:me )?(?:a list of )?(?:the )?(?:names of )?(?:all )?(?:the )?"
    r"(?P<subject>.+?)(?: are there| in the (?:file|dataset|csv))?"
)


def _category(subject, entity):
    # Accept either word order, but leave any extra qualifiers intact.
    noun = re.escape(entity) + r"(?:s|es)?"
    before = re.fullmatch(r"(.+) " + noun, subject)
    after = re.fullmatch(
        noun + r" (?:from|for|in|on|who are|are) (?:the )?(.+)", subject
    )
    match = before or after
    return match[1] if match else None


def _lookup(table, subject):
    headers = [_normal(h) for h in table.headers]
    for name, header in enumerate(headers):
        if not header.endswith(" name"):
            continue
        entity = header[:-5]
        category = _category(subject, entity)
        if not category or not any(c.isalpha() for c in category):
            continue
        rows = sorted(
            (r for group in table.groups for r in group),
            key=lambda r: r.metadata["row_number"],
        )
        id_header = entity + " id"
        identity = headers.index(id_header) if id_header in headers else name
        matches = {}
        for number, row in enumerate(rows, 1):
            if row.metadata["row_number"] != number:
                return
            cells = _cells(row)
            if [_normal(h) for _, h, _ in cells] != headers:
                return
            values = [v for _, _, v in cells]
            for col, value in enumerate(values):
                if col not in (identity, name) and _normal(value) == category:
                    matches.setdefault(col, []).append(
                        (values[identity], values[name], number, value)
                    )
        # An affiliation is the entity's own category, not its opponent's.
        for col, records in matches.items():
            if headers[col].startswith(("opponent ", "opposing ", "rival ")):
                continue
            yield header, headers[col], records


def csv_answer(query, tables, evidence=None):
    request = _REQUEST.fullmatch(_normal(query).rstrip("?.!"))
    if not request:
        return None
    candidates = [
        (table, result)
        for table in tables
        if table.first.metadata["source_file"].lower().endswith(".csv")
        for result in _lookup(table, request["subject"])
    ]
    if len(candidates) != 1:
        return None
    table, (name, column, records) = candidates[0]
    unique = {}
    for key, label, number, _ in records:
        if not key or not label or (key in unique and unique[key][0] != label):
            return None
        unique.setdefault(key, (label, number))
    citation = render("[DOC1]", references([table.first]))
    if evidence is not None:
        evidence.append(
            dict(
                file=table.first.metadata["source_file"],
                page=1,
                rows=[number for _, number in unique.values()],
                columns=[name, column],
            )
        )
    heading = f"**{len(unique)}** matching {_cell(name[:-5])}" + (
        "s" if len(unique) != 1 else ""
    )
    heading += f" ({_cell(column)} = {_cell(records[0][3])}) {citation}"
    if request["action"] in ("count", "how many", "number of"):
        return heading
    lines = [heading, "", f"| {_cell(name.capitalize())} | Data row |", "|---|---:|"]
    lines.extend(f"| {_cell(label)} | {number} |" for label, number in unique.values())
    return "\n".join(lines)
