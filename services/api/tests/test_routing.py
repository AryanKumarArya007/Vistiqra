import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import fitz
import docx
from pptx import Presentation
from pptx.util import Inches
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from openpyxl import Workbook
from openpyxl.drawing.image import Image as SheetImage

with patch.dict(os.environ, AI_API_KEY="offline"):
    from rag import pdf, vision, office, loaders
    from rag.routing import confident_prose


class Routing(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pic = str(self.root / "logo.png")
        Image.new("RGB", (100, 50), "red").save(self.pic)

    def test_pdf_routes_and_mixed_text(self):
        path = str(self.root / "report.pdf")
        with fitz.open() as f:
            for i in range(6):
                p = f.new_page(width=400, height=500)
                if i != 3:
                    p.insert_text((30, 120), "Order AC-021")
                if i in (1, 2):
                    p.insert_image(fitz.Rect(10, 5, 60, 30), filename=self.pic)
                if i in (2, 3):
                    p.insert_image(fitz.Rect(10, 160, 390, 400), filename=self.pic)
                if i == 4:
                    p.draw_line((60, 240), (170, 170))
                if i == 5:
                    for y in (160, 200, 240):
                        p.draw_rect(fitz.Rect(10, y, 390, y + 20), fill=(0.8, 0.8, 0.8))
            f.save(path)
        with patch.object(
            pdf, "smart_image_to_text", return_value="diagram evidence"
        ) as remote:
            docs = pdf.load_pdf_with_ocr(path)
        self.assertEqual(remote.call_count, 3)
        self.assertEqual([d.metadata["page"] for d in docs], list(range(6)))
        for i, d in enumerate(docs):
            self.assertEqual("Order AC-021" in d.page_content, i != 3)
            self.assertEqual("diagram evidence" in d.page_content, i in (2, 3, 4))

    def test_repeated_isolated_figure_keeps_page_text_and_highlight_position(self):
        import json
        from preview import render_preview

        path = self.root / "figures.pdf"
        with fitz.open() as f:
            for i, y in enumerate([150, 300]):
                p = f.new_page(width=400, height=500)
                p.insert_text((30, 50), f"Reference {i}")
                p.insert_image(fitz.Rect(100, y, 300, y + 100), filename=self.pic)
            f.save(path)

        def read_figure(path, layout):
            with Image.open(path) as img:
                self.assertEqual(img.size, (636, 336))
            layout.append(["Result", 50, 50, 10, 10])
            return "Result 72"

        with patch.object(vision, "PAGE_CACHE_DIR", str(self.root)), patch.object(
            vision, "_smart_image_to_text_uncached", side_effect=read_figure
        ) as extract:
            docs = pdf.load_pdf_with_ocr(str(path))
        extract.assert_called_once()
        for i, doc in enumerate(docs):
            self.assertIn(f"Reference {i}", doc.page_content)
            self.assertIn("Result 72", doc.page_content)
            layout = json.loads((self.root / f"layout-{i+1}.json").read_text())
            self.assertAlmostEqual(layout[0][1], 50)
            self.assertAlmostEqual(layout[0][2], 40 + 30 * i)
            response = render_preview(
                path.read_bytes(), path.name, i + 1, layout=True, ocr=layout
            )
            words = json.loads(response.body)["words"]
            self.assertEqual(words[0][0], "Reference")
            self.assertEqual(words[-1][0], "Result")

    def test_preserve_whole_diagram_when_visual_context_extends_outside_picture(self):
        with fitz.open() as f:
            for case in ("arrow", "overlay", "scan", "rotated", "multiple"):
                p = f.new_page(width=400, height=500)
                p.insert_image(fitz.Rect(100, 150, 300, 250), filename=self.pic)
                if case != "scan":
                    p.insert_text((20, 70), "Context")
                if case == "arrow":
                    p.draw_line((30, 80), (180, 200))
                elif case == "overlay":
                    p.insert_text((120, 180), "label")
                elif case == "rotated":
                    p.set_rotation(90)
                elif case == "multiple":
                    p.insert_image(fitz.Rect(100, 300, 300, 400), filename=self.pic)
                self.assertEqual(pdf._visual_region(p, p.get_text()), p.rect, case)

    def test_ocr_needs_confidence_and_coverage(self):
        img = Image.new("RGB", (500, 500), "white")
        draw = ImageDraw.Draw(img)
        draw.text((10, 10), "The office is open every day.", fill="black")
        img.save(self.pic)
        page = dict(
            rec_boxes=[[0, 0, 270, 40]],
            rec_texts=["The office is open every day."],
            rec_scores=[0.99],
        )
        self.assertTrue(confident_prose(self.pic, page))
        self.assertFalse(confident_prose(self.pic, dict(page, rec_scores=[0.72])))
        draw.line((20, 200, 300, 350), fill="black", width=4)
        img.save(self.pic)
        self.assertFalse(confident_prose(self.pic, page))

    def test_scan_routes_by_ocr_quality(self):
        from unittest.mock import Mock
        from sys import modules

        ocr = Mock()
        line = "The office opens every day at nine."
        page = dict(rec_boxes=[[0, 0, 500, 100]], rec_texts=[line], rec_scores=[0.99])
        ocr.recognize.return_value = ([line], page)
        img = Image.new("RGB", (500, 500), "white")
        ImageDraw.Draw(img).text((20, 20), line, fill="black")
        img.save(self.pic)
        with patch.dict(modules, {"rag.ocr": ocr}), patch.object(
            vision, "describe", return_value="TEXT\nCorrected"
        ) as request:
            self.assertEqual(vision._smart_image_to_text_uncached(self.pic), line)
            request.assert_not_called()
            page["rec_scores"] = [0.6]
            self.assertIn("Corrected", vision._smart_image_to_text_uncached(self.pic))
            request.assert_called_once()

    def test_one_visual_request(self):
        with patch.object(
            vision, "describe", return_value="CHART\nRevenue rose"
        ) as request:
            self.assertIn(
                "[VISION ANALYSIS - CHART]",
                vision._smart_image_to_text_uncached(self.pic),
            )
            request.assert_called_once()

    def test_word_header_and_body(self):
        f = self.root / "report.docx"
        d = docx.Document()
        d.sections[0].header.paragraphs[0].add_run().add_picture(
            self.pic, width=Inches(0.6)
        )
        d.add_paragraph("Invoice")
        d.add_picture(self.pic, width=Inches(3))
        d.add_table(rows=1, cols=2).cell(0, 1).text = "Total 27"
        d.save(f)
        with patch.object(
            office, "smart_image_to_text", return_value="body chart"
        ) as remote:
            text = office.load_docx(str(f))[0].page_content
        remote.assert_called_once()
        self.assertTrue(
            text.index("Invoice") < text.index("body chart") < text.index("Total 27")
        )

    def test_slide_native_content_and_pictures(self):
        f = self.root / "slides.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        group = slide.shapes.add_group_shape()
        group.shapes.add_textbox(0, 0, Inches(3), Inches(1)).text = "Forecast"
        slide.shapes.add_table(1, 2, 0, 0, Inches(3), Inches(1)).table.cell(
            0, 1
        ).text = "Annual"
        data = CategoryChartData()
        data.categories = ["March", "April"]
        data.add_series("Units", (12, 34))
        slide.shapes.add_chart(
            XL_CHART_TYPE.COLUMN_CLUSTERED, 0, 0, Inches(3), Inches(2), data
        )
        slide.shapes.add_picture(self.pic, 0, 0, width=Inches(0.5))
        prs.slides.add_slide(prs.slide_layouts[6]).shapes.add_picture(
            self.pic, 0, 0, width=Inches(0.5)
        )
        prs.save(f)
        with patch.object(
            office, "smart_image_to_text", return_value="picture"
        ) as remote:
            docs = office.load_pptx(str(f))
        remote.assert_called_once()
        for expected in ["Forecast", "Annual", "Units", "April: 34"]:
            self.assertIn(expected, docs[0].page_content)
        self.assertEqual(docs[1].page_content, "picture")

    def test_sheet_picture_outside_cells(self):
        f = self.root / "sheet.xlsx"
        book = Workbook()
        book.active["A1"] = "Sales"
        book.active.add_image(SheetImage(self.pic), "D8")
        book.save(f)
        with patch.object(office, "smart_image_to_text", return_value="bar chart"):
            self.assertIn("Sales\nbar chart", office.load_xlsx(str(f))[0].page_content)

    def test_tiff_pages(self):
        f = self.root / "scan.tif"
        Image.new("RGB", (40, 40), "white").save(
            f, save_all=True, append_images=[Image.new("RGB", (40, 40), "black")]
        )
        with patch.object(
            loaders, "smart_image_to_text", side_effect=["first", "second"]
        ):
            docs = loaders.load_image(str(f))
        self.assertEqual(
            [(d.metadata["page"], d.page_content) for d in docs],
            [(0, "first"), (1, "second")],
        )
