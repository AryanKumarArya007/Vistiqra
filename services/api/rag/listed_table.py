"""Render unambiguous whole-table requests from stored PDF cells."""

import re

from .citations import references, render
from .continuations import _index, _page, _part


def _cell(value):
    value = " ".join(str(value).split())
    return re.sub(r"([\\|`*_\[\]<>~])", r"\\\1", value)


def _cells(row):
    columns = []
    for key, value in row.metadata.items():
        if key.startswith("col_"):
            _, index, name = key.split("_", 2)
            columns.append((int(index), name.replace("_", " "), value))
    return sorted(columns)


def listed_table(query, chunks):
    # Do not bypass reasoning for summaries, comparisons or filtered lists.
    request = re.fullmatch(
        r"(?:please )?(?:list|show|display|reproduce|print) (?:the )?(.+)",
        " ".join(query.split()).rstrip("?.!"),
        re.I,
    )
    if not request:
        return None
    title = request[1].strip(' "')
    if len(title.split()) < 2:
        return None
    heading = re.compile(
        r"^(?:\d+(?:\.\d+)*[.)]?\s+)?"
        + r"\s+".join(map(re.escape, title.split()))
        + r"[ \t]*$",
        re.I | re.M,
    )
    tables, pages, chains = _index(chunks)
    matches = []
    for chain in {id(c): c for c in chains.values()}.values():
        first = chain[0][0]
        key = _page(first)
        if len(tables[key]) != 1:
            continue
        headers = [name for _, name, _ in _cells(first)]
        header = " ".join(headers).casefold()
        for doc in pages[key]:
            match = heading.search(doc.page_content)
            if not match:
                continue
            tail = doc.page_content[match.end() :]
            if header in " ".join(tail.split()).casefold():
                matches.append((chain, headers, " ".join(match[0].split())))
                break
    if len(matches) != 1:
        return None
    chain, headers, heading_text = matches[0]
    lines = [
        "### " + _cell(heading_text),
        "",
        "| " + " | ".join(map(_cell, headers)) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    refs = references([_part(group, []) for group in chain])
    for number, group in enumerate(chain, 1):
        citation = render(f"[DOC{number}]", refs)
        for row in sorted(group, key=lambda r: r.metadata["row_number"]):
            cells = [_cell(value) for _, _, value in _cells(row)]
            if len(cells) != len(headers):
                return None
            lines.append("| " + " | ".join(cells) + f" {citation} |")
    return "\n".join(lines)
