"""Match queries to tables independently of individual row similarity."""

from dataclasses import dataclass
from collections import defaultdict
from .continuations import _index
from .listed_table import _cells, _cell
from .citations import references, render
from .neighbors import get_dedup_key
from .sections import file_key, page


@dataclass
class Table:
    title: str
    headers: list
    groups: list

    @property
    def first(self):
        return self.groups[0][0]

    def description(self):
        samples = [
            str(_cells(row)[0][2])[:65]
            for group in self.groups
            for row in group[:3]
            if _cells(row)
        ]
        return " | ".join(
            [file_key(self.first)[0], self.title, *self.headers, *samples]
        )[:900]


def catalog(chunks, sections):
    _, _, chains = _index(chunks)
    groups = defaultdict(list)
    for doc in chunks:
        if doc.metadata.get("type") == "table_row":
            groups[file_key(doc), page(doc), doc.metadata.get("table_id")].append(doc)
    tables = []
    for (file, number, _), rows in groups.items():
        first = rows[0]
        chain = chains.get(get_dedup_key(first), [rows])
        if chain[0][0] is not first:
            continue
        headers = [name for _, name, _ in _cells(first)]
        if not headers:
            continue
        title = (
            first.metadata.get("table_title") or first.metadata.get("sheet_name") or ""
        )
        lines = sections.by_page[file, number]
        for line, section in lines if not title or title.startswith("Table ") else []:
            if line.strip(" |").casefold() == headers[0].casefold():
                title = sections.titles[section]
                break
        tables.append(Table(title, headers, chain))
    return tables


def previous_table(history, tables):
    if not history or history[-1]["role"] != "assistant":
        return None
    previous = history[-1]["text"]
    candidates = []
    for table in tables:
        if not previous.startswith("### " + _cell(table.title or "Results") + "\n"):
            continue
        refs = references([group[0] for group in table.groups])
        if any(render(f"[{ref}]", refs) in previous for ref in refs):
            candidates.append(table)
    return candidates[0] if len(candidates) == 1 else None


def match_tables(query, tables, model, previous=None):
    if not tables:
        return []
    scores = model.predict([(query, t.description()) for t in tables])
    ranked = sorted(zip(tables, scores), key=lambda pair: pair[1], reverse=True)
    # A wide CSV's relevant columns can be beyond the reranker's text window.
    csvs = [t for t in tables if str(file_key(t.first)[0]).lower().endswith(".csv")]
    keep = {
        id(t)
        for t in csvs
        if len(csvs) == 1 or file_key(t.first)[0].casefold() in query.casefold()
    }
    return ranked[:4] + [
        pair for pair in ranked[4:] if pair[0] is previous or id(pair[0]) in keep
    ]
