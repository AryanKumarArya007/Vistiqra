"""Capture the supporting spans before document IDs become page labels."""

import re
from difflib import SequenceMatcher
from .citations import _MARKER, references


def _clean(value):
    return " ".join(value.split())


def _supporting_span(passage, claim):
    # Only use a distinctive contiguous match when a quote is missing.
    words = list(re.finditer(r"\w+", passage))
    answer = re.findall(r"\w+", claim.casefold())

    match = SequenceMatcher(
        None, [m[0].casefold() for m in words], answer, autojunk=False
    ).find_longest_match()
    if match.size >= 4:
        span = _clean(passage[words[match.a].start():words[match.a + match.size - 1].end()])
        if 18 <= len(span) <= 600:
            return span


def capture(raw, docs, query):
    refs = references(docs)
    found = {}
    for match in _MARKER.finditer(raw):
        claim = raw[: match.start()].split("\n")[-1][-600:]
        quoted = re.match(r"\s*<support>(.*?)</support>", raw[match.end() :], re.S)
        for num in re.findall(r"\d+", match["group"] or match["bare"]):
            info = refs.get("DOC" + num)
            if not info or not info["start_page"]:
                continue
            doc = docs[int(num) - 1]
            file, page = info["source_file"], info["start_page"]
            item = found.setdefault(
                (file, page), dict(file=file, page=page, quotes=[], rows=[])
            )
            row = doc.metadata.get("row_number")
            if row and file.lower().endswith((".csv", ".xlsx")):
                if row not in item["rows"]:
                    item["rows"].append(row)
            quote = _clean(quoted[1]) if quoted else ""
            if not (4 <= len(quote) <= 600 and quote in _clean(doc.page_content)):
                quote = _supporting_span(doc.page_content, claim)
            if quote and quote not in item["quotes"] and len(item["quotes"]) < 20:
                item["quotes"].append(quote)
    cleaned = re.sub(r"[ \t]*<support>.*?(?:</support>|$)", "", raw, flags=re.S)
    return cleaned, list(found.values())
