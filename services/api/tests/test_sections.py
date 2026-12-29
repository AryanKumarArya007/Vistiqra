from unittest import TestCase
from langchain_core.documents import Document
from rag.sections import Sections
from rag.catalog import catalog, match_tables
from unittest.mock import Mock


def part(n, text, file="a.pdf"):
    return Document(
        page_content=text,
        metadata=dict(
            source_file=file, start_page=n, stable_id=f"{file}::{n}", chunk_id=n
        ),
    )


class Structure(TestCase):
    def test_table_semantics(self):
        docs = [
            part(1, "## Freight\nDestination\nPrice"),
            part(2, "## Seats\nSeat\nCount"),
        ]
        for i, name in enumerate(["Destination", "Seat"], 1):
            row = part(i, "sample")
            row.metadata.update(
                type="table_row",
                table_id=1,
                stable_id=f"row{i}",
                **{f"col_0_{name}": "sample"},
            )
            docs.append(row)
        tables = catalog(docs, Sections(docs))
        model = Mock()
        model.predict.return_value = [-1, 4]
        best = match_tables("Where can we sit?", tables, model)[0][0]
        self.assertEqual(best.title, "Seats")
        self.assertIn("Seat", best.description())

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
