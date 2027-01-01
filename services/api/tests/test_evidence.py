import unittest
import fitz
import json
from langchain_core.documents import Document
from preview import render_preview
from rag.evidence import capture


class Evidence(unittest.TestCase):
    def test_only_quotes_found_in_the_cited_document_are_kept(self):
        docs = [
            Document(
                page_content="The refund window starts on delivery.",
                metadata={"source_file": f, "start_page": n},
            )
            for n, f in enumerate(["a.pdf", "b.pdf"], 1)
        ]
        clean, spans = capture(
            "First [DOC1]<support>invented words</support>. Second [DOC2]<support>The refund window starts on delivery.</support>.",
            docs,
            "when?",
        )
        self.assertEqual(clean, "First [DOC1]. Second [DOC2].")
        self.assertEqual(spans[0]["quotes"], [])
        self.assertEqual(spans[1]["page"], 2)
        self.assertEqual(spans[1]["quotes"], [docs[1].page_content])

    def test_pdf_coordinates_follow_rotation(self):
        with fitz.open() as pdf:
            page = pdf.new_page(width=300, height=500)
            page.insert_text((50, 400), "Important statement")
            page.set_rotation(90)
            preview = json.loads(
                render_preview(pdf.tobytes(), "a.pdf", 1, layout=True).body
            )
            text, x, y, w, h = preview["words"][0]
            self.assertEqual(text, "Important")
            self.assertTrue(17 < x < 23 and 15 < y < 20 and w > 0 and h > 0)

    def test_csv_ranking_keeps_only_contributing_rows(self):
        from rag.csv_analysis import calculate
        from rag.catalog import Table

        rows = [
            Document(
                page_content="",
                metadata=dict(
                    source_file="sales.csv",
                    type="table_row",
                    start_page=0,
                    end_page=0,
                    row_number=i,
                    col_0_city=city,
                    col_1_price=value,
                ),
            )
            for i, (city, value) in enumerate(
                [("West", "5"), ("East", "6"), ("West", "3")], 1
            )
        ]
        evidence = []
        calculate(
            Table("", ["city", "price"], [rows]),
            dict(
                columns=["city"],
                metrics=[["sum", "price"]],
                sort=[[1, "desc"]],
                limit=1,
                where=[],
            ),
            evidence,
        )
        self.assertEqual(evidence[0]["rows"], [1, 3])
        self.assertEqual(evidence[0]["columns"], ["city", "price"])
