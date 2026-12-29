from unittest import TestCase
from langchain_core.documents import Document
from rag.sections import Sections
from rag.catalog import catalog, match_tables
from unittest.mock import Mock
from rag.listed_table import verified_table, UNVERIFIED


def part(n, text, file="a.pdf"):
    return Document(
        page_content=text,
        metadata=dict(
            source_file=file, start_page=n, stable_id=f"{file}::{n}", chunk_id=n
        ),
    )


class Structure(TestCase):
    def test_coverage_is_by_identity_not_unique_values(self):
        rows = [part(i, "same") for i in (1, 2)]
        for i, row in enumerate(rows):
            row.metadata.update(col_0_Name="same", row_number=i + 1)
        self.assertEqual(verified_table([rows], ["Name"], "Roster").count("| same"), 2)
        self.assertEqual(
            verified_table([rows], ["Name"], "Roster", {"a.pdf::1": True}), UNVERIFIED
        )
        self.assertEqual(
            verified_table([[rows[0], rows[0]]], ["Name"], "Roster"), UNVERIFIED
        )
        rows[1].metadata["row_number"] = 4
        self.assertEqual(verified_table([rows], ["Name"], "Roster"), UNVERIFIED)

    def test_follow_section_in_both_directions(self):
        docs = [
            part(1, "## Travel\nFirst"),
            part(2, "Middle"),
            part(3, "Final\n## Refunds\nExclude"),
            part(4, "Separate"),
        ]
        index = Sections(docs)
        result = index.expand([docs[1]], [])
        self.assertEqual(
            [x.page_content for x in result], ["## Travel\nFirst", "Final"]
        )
        self.assertEqual(index.expand([docs[1]], [], budget=2), [])
        self.assertEqual(index.expand([docs[1]], result), [])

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
