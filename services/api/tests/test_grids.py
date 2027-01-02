import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import fitz
from openpyxl import Workbook
from docx import Document
from rag.tables import table_documents
from rag.listed_table import _cells


class Grids(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        table_documents.clear()
        self.addCleanup(table_documents.clear)
        with patch.dict(os.environ, AI_API_KEY="offline"):
            from rag import pdf, office
        self.office = office
        self.pdf = pdf

    def test_sheet_separated_tables_and_offsets(self):
        w = Workbook()
        s = w.active
        s.append(["Region", "Q1", None, None, "Item", "Cost"])
        s.append([None, "Sales", "Fees", None, "Bag", 9])
        s.append(["North", 50, 4])
        s.append([None, 60, None])
        s.merge_cells("A1:A2")
        s.merge_cells("B1:C1")
        s.merge_cells("A3:A4")
        s.append([])
        s.append(["Stock", "Count"])
        s.append(["Book", 25])
        s["Z999"].number_format = "0%"
        path = self.path / "a.xlsx"
        w.save(path)
        self.office.load_xlsx(str(path))
        self.assertEqual(len(table_documents), 4)
        self.assertEqual(len({d.metadata["table_id"] for d in table_documents}), 3)
        self.assertEqual(
            _cells(table_documents[1]),
            [(0, "Region", "North"), (1, "Q1 / Sales", "60"), (2, "Q1 / Fees", "")],
        )
        self.assertEqual(table_documents[-1].metadata["source_row"], 6)

    def test_named_tables_touching_in_one_sheet(self):
        from openpyxl.worksheet.table import Table

        w = Workbook()
        s = w.active
        s.append(["Item", "Units", "Item", "Units"])
        s.append(["Cup", 4, "Pen", 9])
        s.add_table(Table(displayName="Office", ref="A1:B2"))
        s.add_table(Table(displayName="School", ref="C1:D2"))
        path = self.path / "two.xlsx"
        w.save(path)
        self.office.load_xlsx(str(path))
        self.assertEqual(
            [r.metadata["table_title"] for r in table_documents], ["Office", "School"]
        )
        self.assertEqual(_cells(table_documents[1])[1][2], "9")

    def test_word_merged_rows_and_columns(self):
        d = Document()
        d.add_paragraph("Quarterly sales")
        t = d.add_table(rows=4, cols=3)
        t.cell(0, 0).merge(t.cell(1, 0)).text = "Area"
        t.cell(0, 1).merge(t.cell(0, 2)).text = "Q2"
        t.cell(1, 1).text = "Cost"
        t.cell(1, 2).text = "Units"
        t.cell(2, 0).merge(t.cell(3, 0)).text = "East"
        t.cell(2, 1).text = "7"
        t.cell(3, 2).text = "15"
        path = self.path / "a.docx"
        d.save(path)
        self.office.load_docx(str(path))
        self.assertEqual(len(table_documents), 2)
        self.assertEqual(
            _cells(table_documents[-1]),
            [(0, "Area", "East"), (1, "Q2 / Cost", ""), (2, "Q2 / Units", "15")],
        )

    def test_pdf_geometry_distinguishes_blank_from_merged(self):
        path = self.path / "a.pdf"
        with fitz.open() as d:
            p = d.new_page()
            for x, y in [(50, 50), (150, 50), (250, 90), (350, 50)]:
                p.draw_line((x, y), (x, 210))
            for y, x in [(50, 50), (90, 150), (130, 50), (170, 150), (210, 50)]:
                p.draw_line((x, y), (350, y))
            for x, y, v in [
                (60, 70, "Region"),
                (160, 70, "Q1"),
                (160, 110, "Sales"),
                (260, 110, "Fees"),
                (60, 150, "North"),
                (160, 150, "50"),
                (160, 190, "60"),
            ]:
                p.insert_text((x, y), v)
            d.save(path)
        with patch.object(self.pdf, "smart_image_to_text") as vision:
            self.pdf.load_pdf_with_ocr(str(path))
            vision.assert_not_called()
        self.assertEqual(len(table_documents), 2)
        self.assertEqual(
            _cells(table_documents[1]),
            [(0, "Region", "North"), (1, "Q1 / Sales", "60"), (2, "Q1 / Fees", "")],
        )

    def test_visual_table_keeps_only_complete_rows(self):
        from rag.grid import visual_grids

        data = "| Category | Cost |\n|---|---|\n| Retail | 19 |"
        self.assertEqual(next(visual_grids(data)).rows[1], ["Retail", "19"])
        self.assertEqual(list(visual_grids(data + "\n| Incomplete |")), [])
        self.assertEqual(list(visual_grids(data + "\n| ... | ... |")), [])

    def test_merged_pdf_query_uses_all_rows(self):
        from rag.catalog import catalog
        from rag.sections import Sections
        from rag.quick_tables import Lookup, quick_answer

        self.test_pdf_geometry_distinguishes_blank_from_merged()
        for i, doc in enumerate(table_documents):
            doc.metadata.update(start_page=1, end_page=1, stable_id=str(i))
        tables = catalog(table_documents, Sections(table_documents))
        result = quick_answer(
            "Total Q1 sales for North", [Lookup(t) for t in tables], []
        )
        self.assertIn("| 110 |", result)
        self.assertIn("[a.pdf | Page 1]", result)

    def test_explicit_off_headers_and_shared_decisions(self):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from rag.catalog import catalog
        from rag.sections import Sections
        from rag.quick_tables import Lookup, exact_rows

        book = Document()
        book.add_heading("7. Workshop Calendar", 1)
        book.add_paragraph("Spring")
        t = book.add_table(rows=4, cols=4)
        for i, values in enumerate(
            [
                ["Session", "City", "Plan", "Review"],
                ["Drawing", "Kyoto", "Pending", ""],
                ["Music", "Rome", "Approved", ""],
                ["Coding", "Lima", "Final", "Final"],
            ]
        ):
            flag = OxmlElement("w:tblHeader")
            if i:
                flag.set(qn("w:val"), ["", "off", "false", "0"][i])
            t.rows[i]._tr.get_or_add_trPr().append(flag)
            for cell, value in zip(t.rows[i].cells, values):
                cell.text = value
        t.cell(1, 2).merge(t.cell(1, 3)).text = "Pending"
        t.cell(2, 2).merge(t.cell(3, 2)).text = "Approved"
        path = self.path / "calendar.docx"
        book.save(path)
        self.office.load_docx(str(path))
        for i, row in enumerate(table_documents):
            row.metadata.update(stable_id=str(i), start_page=1, end_page=1)
        index = [Lookup(t) for t in catalog(table_documents, Sections(table_documents))]
        self.assertEqual(len(table_documents), 3)
        for query in [
            "show the pending session in Workshop Calendar",
            "which session is pending?",
            "details for Drawing in table 1",
        ]:
            evidence = []
            result = exact_rows(query, index, evidence)
            self.assertIn("Kyoto", result)
            self.assertNotIn("Rome", result)
            self.assertEqual(result.count("Pending"), 1)
            self.assertEqual(evidence[0]["rows"], [1])
        answer = exact_rows("Which sessions are approved?", index, [])
        self.assertIn("Music", answer)
        self.assertIn("Coding", answer)
        self.assertIsNone(exact_rows("Which sessions are not approved?", index, []))
        self.assertIsNone(
            exact_rows("Which sessions are approved in Berlin?", index, [])
        )

    def test_slide_shared_headers_and_direction(self):
        from pptx import Presentation
        from pptx.util import Inches
        from rag.quick_tables import Lookup, exact_rows
        from rag.sections import Sections
        from rag.catalog import catalog

        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[5])
        slide.shapes.title.text = "Parcel Log"
        table = slide.shapes.add_table(4, 3, 0, 0, Inches(6), Inches(3)).table
        table.cell(0, 0).merge(table.cell(1, 0))
        table.cell(0, 0).text = "Parcel"
        table.cell(0, 1).merge(table.cell(0, 2))
        table.cell(0, 1).text = "Route"
        table.cell(1, 1).text = "From"
        table.cell(1, 2).text = "To"
        for r, values in enumerate(
            [["Alpha", "York", "Dover"], ["Beta", "Dover", "Bath"]], 2
        ):
            for c, value in enumerate(values):
                table.cell(r, c).text = value
        path = self.path / "parcels.pptx"
        deck.save(path)
        self.office.load_pptx(str(path))
        for i, row in enumerate(table_documents):
            row.metadata.update(stable_id=str(i), start_page=1, end_page=1)
        index = [Lookup(t) for t in catalog(table_documents, Sections(table_documents))]
        answer = exact_rows("Which parcel to Dover?", index, [])
        self.assertIn("Alpha", answer)
        self.assertNotIn("Beta", answer)
        self.assertIn("Beta", exact_rows("Which parcel from Dover?", index, []))
        self.assertIn(
            "couldn't verify", exact_rows("Which parcel from Bath?", index, [])
        )
