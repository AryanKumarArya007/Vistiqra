"""Query-time structure for saved indexes. Never write inferred text to Chroma."""

from collections import defaultdict
from langchain_core.documents import Document
import re
from .neighbors import get_dedup_key


def file_key(doc):
    return doc.metadata.get("source_file"), doc.metadata.get("file_hash")


def page(doc):
    return doc.metadata.get("start_page", 0)


def heading(line):
    line = line.strip()
    if not line or len(line) > 120 or line.startswith(("[", "|")):
        return False
    if re.match(r"^#{1,6}\s+\S", line):
        return True
    if line.endswith((".", "?", "!", ";")):
        return False
    return bool(
        re.match(
            r"^(?:(?:section|chapter|part)\s+\w+|\d+(?:\.\d+)*[.)]?)\s+[A-Z]",
            line,
            re.I,
        )
    ) or (line.isupper() and len(line.split()) >= 2 and "|" not in line)


class Sections:
    def __init__(self, chunks):
        self.groups = defaultdict(list)
        self.members = defaultdict(list)
        self.titles = {}
        self.by_page = defaultdict(list)
        self.fragments = defaultdict(list)
        current = {}
        for doc in chunks:
            if doc.metadata.get("type") == "table_row" or doc.metadata.get(
                "is_summary_chunk"
            ):
                continue
            file = file_key(doc)
            key = get_dedup_key(doc)
            lines = doc.page_content.splitlines()
            for i, line in enumerate(lines):
                if heading(line):
                    title = line.strip().lstrip("# ").strip()
                    if i + 1 < len(lines) and re.fullmatch(
                        r"[a-z][a-z -]{0,38}", lines[i + 1]
                    ):
                        title += " " + lines[i + 1]
                    if self.titles.get(current.get(file)) != title:
                        current[file] = (file, key, i)
                        self.titles[current[file]] = title
                section = current.get(file)
                if not section or not line.strip():
                    continue
                if section not in self.members[key]:
                    self.members[key].append(section)
                    self.groups[section].append(doc)
                self.by_page[file, page(doc)].append((line, section))
                self.fragments[section, key].append(line)

    def expand(self, hits, linked, budget=10000):
        """Grow outward from ranked text hits, stopping at section boundaries."""
        used = {get_dedup_key(d) for d in [*hits, *linked]}
        extra = {}
        for hit in hits:
            anchor = get_dedup_key(hit)
            if hit.metadata.get("is_vision_content"):
                continue
            for section in reversed(self.members.get(anchor, ())):
                docs = self.groups[section]
                center = next(
                    i for i, d in enumerate(docs) if get_dedup_key(d) == anchor
                )
                for i in sorted(range(len(docs)), key=lambda i: abs(i - center)):
                    doc = docs[i]
                    key = get_dedup_key(doc)
                    if key in used:
                        continue
                    if key in extra:
                        if anchor not in extra[key].metadata["continuation_for"]:
                            extra[key].metadata["continuation_for"].append(anchor)
                        continue
                    text = "\n".join(self.fragments[section, key])
                    if len(text) > budget:
                        break
                    budget -= len(text)
                    extra[key] = Document(
                        page_content=text,
                        metadata={**doc.metadata, "continuation_for": [anchor]},
                    )
        return sorted(extra.values(), key=lambda d: d.metadata.get("chunk_id", 0))

    def title(self, doc):
        groups = self.members.get(get_dedup_key(doc))
        return self.titles[groups[-1]] if groups else ""

    def passage(self, doc):
        title = self.title(doc)
        return (
            f"{title}\n{doc.page_content}"
            if title and title not in doc.page_content
            else doc.page_content
        )
