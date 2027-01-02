"""Render unambiguous whole-table requests from stored PDF cells."""

import re
import json

from .citations import references, render
from .continuations import _index, _page
from .neighbors import get_dedup_key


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


def listed_table(query, chunks, evidence=None):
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
    return verified_table(chain, headers, heading_text, evidence=evidence)


UNVERIFIED = "I couldn't verify every indexed row of this table. Please check the original document."


def verified_table(chain, headers, heading_text, decisions=None, evidence=None):
    """Require one decision per indexed row and one rendered line per inclusion."""
    expected = {get_dedup_key(row) for group in chain for row in group}
    if not expected or len(expected) != sum(map(len, chain)):
        return UNVERIFIED
    if decisions is None:
        decisions = dict.fromkeys(expected, True)
    if set(decisions) != expected or any(
        type(value) is not bool for value in decisions.values()
    ):
        return UNVERIFIED
    included = {key for key, value in decisions.items() if value}
    emitted = set()
    lines = [
        "### " + _cell(heading_text),
        "",
        "| " + " | ".join(map(_cell, headers)) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    refs = references([group[0] for group in chain])
    for number, group in enumerate(chain, 1):
        citation = render(f"[DOC{number}]", refs)
        ref = refs[f"DOC{number}"]
        source = dict(
            file=ref["source_file"], page=ref["start_page"], rows=[], quotes=[]
        )
        if source["file"].lower().endswith(".docx"):
            source["table"] = group[0].metadata.get("table_id")
        positions = sorted(row.metadata["row_number"] for row in group)
        if positions != list(range(positions[0], positions[0] + len(group))):
            return UNVERIFIED
        for row in sorted(group, key=lambda r: r.metadata["row_number"]):
            key = get_dedup_key(row)
            fields = _cells(row)
            if [name.casefold() for _, name, _ in fields] != [
                name.casefold() for name in headers
            ]:
                return UNVERIFIED
            if key not in included:
                continue
            cells = [_cell(value) for _, _, value in fields]
            source["rows"].append(
                row.metadata.get("source_row", row.metadata["row_number"])
            )
            if source["file"].lower().endswith((".pdf", ".docx", ".pptx")):
                source["quotes"].extend(
                    str(value) for _, _, value in fields if len(str(value)) >= 5
                )
            spans = json.loads(row.metadata.get("column_spans", "{}"))
            if spans and len(included) == 1:
                lines = lines[:2]
                col = 0
                while col < len(headers):
                    width = spans.get(str(col), 1)
                    label = " + ".join(_cell(h) for h in headers[col : col + width])
                    lines.append(f"- **{label}** — {cells[col] or 'Unspecified'}")
                    col += width
                lines.extend(["", citation])
            else:
                lines.append("| " + " | ".join(cells) + f" {citation} |")
            emitted.add(key)
        if evidence is not None and source["rows"]:
            evidence.append(source)
    if emitted != included:
        return UNVERIFIED
    if not included:
        return "No indexed rows match the requested conditions. " + " ".join(
            render(f"[{key}]", refs) for key in refs
        )
    return "\n".join(lines)
