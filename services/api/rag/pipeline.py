"""Per-chat search state. The process shares only model weights across loads."""

import json
from .metrics import timed
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage
from .answer import answer
from .context_retry import answer_with_fallback
from .progress import report
from .chunks import prepare
from .loaders import load_folder
from .neighbors import parents
from .ranking import rank
from .search import lexical_index, search
from .tables import table_documents
from .vectors import dense_index
from .listed_table import listed_table
from .sections import Sections
from .catalog import catalog, match_tables
from .ranking import reranker


class KnowledgeBase:
    @timed("knowledge_base")
    def __init__(self, folder="mydir", snapshot=None):
        table_documents.clear()
        if snapshot and snapshot.exists():
            self.chunks = [
                Document(**entry) for entry in json.loads(snapshot.read_text("utf8"))
            ]
        else:
            self.chunks = prepare(load_folder(folder, strict=bool(snapshot)))
        if not self.chunks:
            raise ValueError("No readable content found")
        if snapshot and not snapshot.exists():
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
        self.bm25 = lexical_index(self.chunks)
        self.retriever = dense_index(self.chunks)

    def close(self):
        self.retriever.vectorstore._client.close()
        table_documents.clear()

    def ask(self, query, history):
        table = listed_table(query, self.chunks)
        if table:
            return {"text": table, "raw": table}
        messages = [
            (HumanMessage if item["role"] == "user" else AIMessage)(
                content=item["text"]
            )
            for item in history[-20:]
        ]
        matches = match_tables(query, self.tables, reranker)
        docs = search(query, self.retriever, self.bm25, self.chunks)
        for table, score in matches:
            if score > 0 and table.first not in docs:
                docs.append(table.first)
        context, hits = rank(query, docs, self.by_id, self.parents, self.sections)
        text, raw = answer_with_fallback(answer, query, context, hits, messages)
        return {"text": text, "raw": raw}
