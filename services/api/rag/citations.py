"""Resolve model references using only the passages from this answer."""

import re

# Models may use full-width brackets, Markdown emphasis or grouped IDs.
_ID = r"DOC[ \t]*#?[ \t]*[0-9]+"
_GROUP = rf"{_ID}(?:[ \t]*(?:[,;，、&/]|and)[ \t]*(?:{_ID}|[0-9]+)|[ \t]+{_ID})*"
_MARKER = re.compile(
    rf"(?:\\?[\[【［(（〔](?:[ \t*\x60]*)(?P<group>{_GROUP})[ \t*\x60]*\\?[\]】］)）〕]"
    rf"|(?<![\w/=#.-])(?P<bare>{_ID})(?!\w|\.\w))",
    re.IGNORECASE,
)


def references(top_docs):
    result = {}
    for i, doc in enumerate(top_docs, 1):
        meta = doc.metadata
        source = meta.get("source_file", "Unknown")
        start = meta.get("start_page")
        end = meta.get("end_page")
        # Spreadsheet and CSV row documents retain zero-based sheet indices.
        # PDF table rows already have one-based page numbers.
        if meta.get("type") == "table_row" and source.lower().endswith(
            (".xls", ".xlsx", ".csv")
        ):
            if isinstance(start, int) and start >= 0:
                start += 1
            if isinstance(end, int) and end >= 0:
                end += 1
        result[f"DOC{i}"] = dict(source_file=source, start_page=start, end_page=end)
    return result


def _label(info):
    if not info:
        return "[Page unavailable]"
    start, end = info.get("start_page"), info.get("end_page")
    if not isinstance(start, int) or start <= 0:
        page = "Page unavailable"
    elif isinstance(end, int) and end > start:
        page = f"Pages {start}-{end}"
    else:
        page = f"Page {start}"
    return f"[{info['source_file']} | {page}]"


def render(raw_answer, citation_map):
    def replace(match):
        ids = re.findall(r"[0-9]+", match.group("group") or match.group("bare"))
        labels = [_label(citation_map.get("DOC" + num)) for num in ids]
        return " ".join(dict.fromkeys(labels))

    return _MARKER.sub(replace, raw_answer)
