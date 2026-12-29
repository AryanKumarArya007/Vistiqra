from unittest import TestCase
from langchain_core.documents import Document
from rag.sections import Sections


def part(n, text, file="a.pdf"):
    return Document(
        page_content=text,
        metadata=dict(
            source_file=file, start_page=n, stable_id=f"{file}::{n}", chunk_id=n
        ),
    )


class Structure(TestCase):
    def test_sections_across_pages(self):
        docs = [
            part(1, "## Travel policy\nBookings"),
            part(2, "Expenses"),
            part(3, "2. Returns\nRefunds"),
            part(4, "Unrelated", "b.pdf"),
        ]
        index = Sections(docs)
        self.assertEqual(index.passage(docs[1]), "Travel policy\nExpenses")
        self.assertEqual(index.title(docs[2]), "2. Returns")
        self.assertEqual(index.title(docs[3]), "")
        self.assertEqual(docs[1].page_content, "Expenses")
