"""Offline smoke benchmark. Requires local model weights. Never calls Groq."""

import os, time, tempfile
from pathlib import Path
import psutil

os.environ.update(
    HF_HUB_OFFLINE="1",
    AI_API_KEY="offline",
    AI_PROVIDER="groq",
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
    ANONYMIZED_TELEMETRY="False",
)
work = tempfile.mkdtemp()
os.chdir(work)
folder = Path("mydir")
folder.mkdir()
(folder / "notes.txt").write_text("The project launch date is July 14. " * 10)
start = time.monotonic()
from rag.pipeline import KnowledgeBase
from rag import search, answer
from langchain_core.messages import AIMessage

search.generate_queries = lambda q: [q]


class Offline:
    def invoke(self, messages):
        assert "July 14" in messages[-1].content
        return AIMessage(content="July 14 [DOC1]")


answer.llm = Offline()
kb = KnowledgeBase()
print("Initial load and index", time.monotonic() - start)
for _ in range(2):
    start = time.monotonic()
    print(kb.ask("When is the project launch?", []))
    print("Retrieval and rerank", time.monotonic() - start)
print("RSS MiB", psutil.Process().memory_info().rss / 2**20)
