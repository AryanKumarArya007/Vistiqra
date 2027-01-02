"""Per-chat search state. The process shares only model weights across loads."""

import json
import re
from functools import partial
from pathlib import Path
from .metrics import timed
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage
from .answer import answer
from .context_retry import answer_with_fallback
from .progress import report
from .chunks import prepare
from .neighbors import parents
from .ranking import rank
from .search import lexical_index, search
from .tables import table_documents
from .vectors import dense_index
from .listed_table import listed_table
from .csv_lookup import csv_answer
from .csv_analysis import calculate
from .quick_tables import Lookup, quick_answer, exact_rows
from .sections import Sections
from .catalog import catalog, match_tables, previous_table
from .ranking import reranker
from .intent import plan, table_answer
from .models import llm
from .continuations import _part


def _requested_pages(query, chunks):
    """Use complete pages for unambiguous, page-scoped questions in one PDF."""
    match = re.search(
        r"\b(?:on|from|in|summari[sz]e|explain|describe|read)\s+pages?\s+(\d{1,4})"
        r"(?:\s*(?:[-–—]|to|through)\s*(\d{1,4}))?\s*[?.!]?\s*$",
        query,
        re.I,
    )
    if not match or re.search(r"\bpages?\s+\d", query[: match.start()], re.I):
        return []
    first, last = int(match[1]), int(match[2] or match[1])
    if not 1 <= first <= last <= first + 5:
        return []
    sources = {doc.metadata.get("source_file", "") for doc in chunks}
    if len(sources) != 1 or not sources.pop().lower().endswith(".pdf"):
        return []
    pages = set(range(first, last + 1))
    context = [doc for doc in chunks if doc.metadata.get("start_page") in pages]
    if {doc.metadata["start_page"] for doc in context} != pages:
        return []
    return context if sum(len(doc.page_content) for doc in context) <= 15000 else []


def _restore_native_rows(chunks, folder):
    """Recover table structure for old snapshots without invoking vision or rewriting vectors."""
    directory = Path(folder)
    if not directory.is_dir():
        return chunks
    manifest = directory / ".names"
    names = json.loads(manifest.read_text("utf8")) if manifest.exists() else {}
    legacy = {
        d.metadata["source_file"]: d.metadata.get("file_hash")
        for d in chunks
        if d.metadata.get("source_file", "").lower().endswith((".docx", ".pptx"))
        and d.metadata.get("type") != "table_row"
        and not d.metadata.get("native_grid_version")
    }
    if not legacy:
        return chunks
    from .office import load_docx, load_pptx

    for path in directory.iterdir():
        name = names.get(path.name, path.name)
        if name not in legacy or path.suffix.lower() not in (".docx", ".pptx"):
            continue
        before = len(table_documents)
        loader = load_docx if path.suffix.lower() == ".docx" else load_pptx
        loader(str(path), native_only=True)
        rows = table_documents[before:]
        if not rows:
            continue
        chunks = [
            d
            for d in chunks
            if not (
                d.metadata.get("source_file") == name
                and d.metadata.get("type") == "table_row"
                and d.metadata.get("table_title") != "Scanned table"
            )
        ]
        for i, row in enumerate(rows):
            m = row.metadata
            m.update(
                source_file=name,
                file_hash=legacy[name],
                start_page=m["page"],
                end_page=m["page"],
                stable_id=f"{legacy[name]}::native::{i}",
                chunk_id=len(chunks),
            )
            chunks.append(row)
    return chunks


class KnowledgeBase:
    @timed("knowledge_base")
    def __init__(self, folder="mydir", snapshot=None, *, demo=False):
        table_documents.clear()
        self.demo = demo
        if demo:
            from .demo import DemoIndex

            self.retriever = DemoIndex()
            self.chunks = self.retriever.chunks
        elif snapshot and snapshot.exists():
            self.chunks = [
                Document(**entry) for entry in json.loads(snapshot.read_text("utf8"))
            ]
        else:
            from .loaders import load_folder

            documents = load_folder(folder, strict=bool(snapshot))
            report("Chunking")
            self.chunks = prepare(documents)
        if not self.chunks:
            raise ValueError("No readable content found")
        if not demo and snapshot and not snapshot.exists():
            tmp = snapshot.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(
                    [
                        {"page_content": d.page_content, "metadata": d.metadata}
                        for d in self.chunks
                    ]
                ),
                "utf8",
            )
            tmp.replace(snapshot)
        report("Building search index")
        self.by_id = {c.metadata.get("stable_id"): c for c in self.chunks}
        self.parents = parents(self.chunks)
        self.sections = Sections(self.chunks)
        structured = (
            _restore_native_rows(self.chunks, folder)
            if not demo and snapshot
            else self.chunks
        )
        self.tables = catalog(structured, self.sections)
        self.lookups = None
        self.sheet_only = (
            bool(self.tables)
            and not demo
            and all(
                d.metadata.get("source_file", "")
                .lower()
                .endswith((".xlsx", ".csv", ".xls"))
                for d in self.chunks
            )
        )
        # Every passage fits in one prompt. Ranking cannot add evidence here.
        self.direct = (
            not demo
            and not self.tables
            and len(self.chunks) <= 6
            and sum(len(d.page_content) for d in self.chunks) <= 8000
        )
        if self.direct:
            return
        if self.sheet_only:
            # Delay vectorization until a question actually needs semantic retrieval.
            self.retriever = None
            return
        self.bm25 = lexical_index(self.chunks)
        if not demo:
            self.retriever = dense_index(self.chunks)

    def close(self):
        if not self.demo and not self.direct and self.retriever is not None:
            self.retriever.vectorstore._client.close()
        table_documents.clear()

    def ask(self, query, history):
        evidence = []
        generate = partial(answer, evidence=evidence)
        if self.lookups is None:
            self.lookups = [Lookup(t) for t in self.tables]
        table = (
            quick_answer(query, self.lookups, evidence)
            or csv_answer(query, self.tables, evidence)
            or exact_rows(query, self.lookups, evidence)
            or listed_table(query, self.chunks, evidence)
        )
        if table:
            return {"text": table, "raw": table, "evidence": evidence}
        messages = [
            (HumanMessage if item["role"] == "user" else AIMessage)(
                content=item["text"]
            )
            for item in history[-20:]
        ]
        focus = [] if self.demo or self.tables else _requested_pages(query, self.chunks)
        if focus or self.direct:
            context = focus or self.chunks
            text, raw = answer_with_fallback(
                generate, query, context, context, messages
            )
            return {"text": text, "raw": raw, "evidence": evidence}
        previous = previous_table(history, self.tables)
        if len(self.tables) <= 4:
            matches = [(t, 0) for t in self.tables]
        else:
            matches = match_tables(query, self.tables, reranker(), previous)
        mode, selected, condition, alternatives = plan(
            llm, query, history, matches, previous
        )
        if mode == "calculate":
            result = calculate(selected, condition, evidence)
            return {"text": result, "raw": result, "evidence": evidence}
        if mode in ("all", "filter"):
            result = table_answer(llm, selected, query, condition, evidence)
            return {"text": result, "raw": result, "evidence": evidence}
        if mode == "summary":
            parts = [_part(group, []) for group in selected.groups]
            if sum(len(d.page_content) for d in parts) <= 15000:
                text, raw = generate(query, parts, messages)
                return {"text": text, "raw": raw, "evidence": evidence}
        if self.sheet_only and self.retriever is None:
            self.bm25 = lexical_index(self.chunks)
            self.retriever = dense_index(self.chunks)
        docs = search(query, self.retriever, self.bm25, self.chunks, alternatives)
        for table, score in matches:
            if score > 0 and table.first not in docs:
                docs.append(table.first)
        context, hits = rank(query, docs, self.by_id, self.parents, self.sections)
        text, raw = answer_with_fallback(generate, query, context, hits, messages)
        return {"text": text, "raw": raw, "evidence": evidence}
