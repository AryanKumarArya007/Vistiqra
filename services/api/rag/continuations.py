"""Recover page boundaries from the existing index without changing embeddings."""

from collections import defaultdict
from langchain_core.documents import Document
from .neighbors import get_dedup_key


def _page(doc):
    m = doc.metadata
    return (m.get("source_file", ""), m.get("file_hash"), m.get("start_page"))


def _columns(row):
    return tuple(sorted(k.casefold() for k in row.metadata if k.startswith("col_")))


def _part(rows, anchors):
    first = rows[0].metadata
    return Document(
        page_content="Continued table, in document order:\n\n"
        + "\n\n".join(row.page_content for row in rows),
        metadata={
            "source_file": first["source_file"],
            "start_page": first["start_page"],
            "end_page": first["start_page"],
            "stable_id": f"{first['stable_id']}::part",
            "continuation_for": anchors,
        },
    )


def _index(chunks):
    """Join the last table on one PDF page to the first on the next."""
    tables = defaultdict(lambda: defaultdict(list))
    pages = defaultdict(list)
    for doc in chunks:
        key = _page(doc)
        if not key[0].lower().endswith(".pdf") or not isinstance(key[2], int):
            continue
        if doc.metadata.get("type") == "table_row":
            tables[key][doc.metadata["table_id"]].append(doc)
        else:
            pages[key].append(doc)

    chains = {}
    for key in sorted(tables, key=lambda k: k[2]):
        file, digest, page = key
        following = (file, digest, page + 1)
        if following not in tables:
            continue
        left = tables[key][max(tables[key])]
        right = tables[following][min(tables[following])]
        headers = _columns(left[0])
        if not headers or headers != _columns(right[0]):
            continue
        left_title = left[0].metadata.get("table_title")
        right_title = right[0].metadata.get("table_title")
        if (
            left_title
            and right_title
            and left_title != right_title
            and left_title != f"Table {left[0].metadata['table_id']}"
            and right_title != f"Table {right[0].metadata['table_id']}"
        ):
            continue
        chain = chains.setdefault(get_dedup_key(left[0]), [left])
        chain.append(right)
        chains[get_dedup_key(right[0])] = chain

    return tables, pages, chains


def continuations(hits, chunks, sections=None):
    tables, pages, chains = _index(chunks)
    added = {}
    for hit in hits:
        key = _page(hit)
        anchor = get_dedup_key(hit)
        matched = False
        for number, rows in tables.get(key, {}).items():
            if hit.metadata.get("table_id", number) != number:
                continue
            chain = chains.get(get_dedup_key(rows[0]))
            if not chain:
                continue
            matched = True
            for group in chain:
                part_id = get_dedup_key(group[0])
                if part_id not in added:
                    added[part_id] = _part(group, [])
                added[part_id].metadata["continuation_for"].append(anchor)

        # For prose, include the opposite side of a page break even if the
        # second page has no matching terms. Keep the original citation.
        if sections and sections.members.get(anchor):
            # The section index can distinguish a continuation from a new topic.
            continue
        if matched or key not in pages or hit.metadata.get("type") == "table_row":
            continue
        file, digest, page = key
        for direction, edge, other in ((1, -1, 0), (-1, 0, -1)):
            neighbor = pages.get((file, digest, page + direction))
            if not neighbor or get_dedup_key(pages[key][edge]) != anchor:
                continue
            doc = neighbor[other]
            doc_id = get_dedup_key(doc)
            if doc_id not in added:
                added[doc_id] = Document(
                    page_content=doc.page_content,
                    metadata={**doc.metadata, "continuation_for": []},
                )
            added[doc_id].metadata["continuation_for"].append(anchor)
    return list(added.values())
