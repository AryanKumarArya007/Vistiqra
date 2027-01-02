"""Per-chat search state. The process shares only model weights across loads."""

import json
from functools import partial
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
from .sections import Sections
from .catalog import catalog, match_tables, previous_table
from .ranking import reranker
from .intent import plan, table_answer
from .models import llm
from .continuations import _part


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
        self.tables = catalog(self.chunks, self.sections)
        # Every passage fits in one prompt. Ranking cannot add evidence here.
        self.direct = (
            not demo
            and not self.tables
            and len(self.chunks) <= 6
            and sum(len(d.page_content) for d in self.chunks) <= 8000
        )
        if self.direct:
            return
        self.bm25 = lexical_index(self.chunks)
        if not demo:
            self.retriever = dense_index(self.chunks)

    def close(self):
        if not self.demo and not self.direct:
            self.retriever.vectorstore._client.close()
        table_documents.clear()

    def ask(self, query, history):
        evidence = []
        generate = partial(answer, evidence=evidence)
        table = csv_answer(query, self.tables, evidence) or listed_table(
            query, self.chunks, evidence
        )
        if table:
            return {"text": table, "raw": table, "evidence": evidence}
        messages = [
            (HumanMessage if item["role"] == "user" else AIMessage)(
                content=item["text"]
            )
            for item in history[-20:]
        ]
        if self.direct:
            text, raw = answer_with_fallback(
                generate, query, self.chunks, self.chunks, messages
            )
            return {"text": text, "raw": raw, "evidence": evidence}
        previous = previous_table(history, self.tables)
        matches = (
            match_tables(query, self.tables, reranker(), previous)
            if self.tables
            else []
        )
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
        docs = search(query, self.retriever, self.bm25, self.chunks, alternatives)
        for table, score in matches:
            if score > 0 and table.first not in docs:
                docs.append(table.first)
        context, hits = rank(query, docs, self.by_id, self.parents, self.sections)
        text, raw = answer_with_fallback(generate, query, context, hits, messages)
        return {"text": text, "raw": raw, "evidence": evidence}
