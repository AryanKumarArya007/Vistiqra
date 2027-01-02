import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
import jwt
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from openpyxl import Workbook
from pptx import Presentation
from docx import Document

import main
import storage
from preview import render_preview


class PreviewTest(unittest.TestCase):
    def test_pdf_page_and_permissions(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            main, "ROOT", Path(folder)
        ), patch.object(storage, "BUCKET", None), patch.dict(
            os.environ, SERVICE_SECRET="x" * 40
        ):
            chat = "a" * 24
            digest = "b" * 64
            path = Path(folder) / chat / "uploads" / digest
            path.parent.mkdir(parents=True)
            with fitz.open() as pdf:
                pdf.new_page(width=100, height=200)
                pdf.new_page(width=200, height=100).insert_text((10, 30), "Evidence")
                path.write_bytes(pdf.tobytes())
            client = TestClient(main.app)

            def get(**changes):
                fields = dict(
                    chat=chat,
                    digest=digest,
                    op="preview",
                    name="Test.pdf",
                    page=2,
                    exp=int(time.time()) + 60,
                )
                token = jwt.encode(fields | changes, "x" * 40, algorithm="HS256")
                return client.post(
                    "/preview", headers={"Authorization": "Bearer " + token}
                )

            self.assertEqual(client.post("/preview").status_code, 401)
            self.assertEqual(get(op="ask").status_code, 401)
            self.assertEqual(get(chat="c" * 24).status_code, 404)
            self.assertEqual(get(digest="../other").status_code, 400)
            self.assertEqual(get(page=3).status_code, 404)
            self.assertEqual(get(original=True).content, path.read_bytes())
            layout = get(layout=True).json()
            self.assertEqual(layout["words"][0][0], "Evidence")
            self.assertTrue(layout["image"].startswith("data:image/jpeg;base64,"))
            response = get()
            self.assertEqual(response.headers["cache-control"], "private, no-store")
            with Image.open(io.BytesIO(response.content)) as image:
                self.assertEqual(image.width, 2 * image.height)
            (path.parent.parent / "generation").write_text("1")
            self.assertEqual(get().status_code, 404)
            self.assertEqual(get(revision=1).status_code, 200)

    def test_csv_batches_and_quoted_cells(self):
        body = "name,value\n" + "".join(f'"row,{i}",{i}\n' for i in range(1, 102))
        result = json.loads(render_preview(body.encode(), "test.csv", 3).body)
        self.assertEqual(result["start"], 100)
        self.assertEqual(result["rows"][101], ["row,101", "101"])
        with self.assertRaises(HTTPException):
            render_preview(body.encode(), "test.csv", 4)

    def test_office_sources(self):
        def show(doc, name, page):
            out = io.BytesIO()
            doc.save(out)
            return json.loads(render_preview(out.getvalue(), name, page).body)

        book = Workbook()
        book.create_sheet("Evidence").append(["Total", 42])
        self.assertEqual(
            show(book, "test.xlsx", 2), dict(label="Evidence", rows=[["Total", "42"]])
        )
        deck = Presentation()
        for label in ("Start", "Conclusion"):
            deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = label
        self.assertEqual(show(deck, "test.pptx", 2)["text"].strip(), "Conclusion")
        doc = Document()
        doc.add_paragraph("Schedule")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "Friday"
        self.assertEqual(show(doc, "test.docx", 1)["text"], "Schedule\nFriday")

    def test_spreadsheet_layout_and_html_rendering(self):
        from openpyxl.styles import PatternFill

        book = Workbook()
        sheet = book.active
        sheet["A1"] = "Group"
        sheet["A1"].fill = PatternFill("solid", fgColor="AABBCC")
        sheet.merge_cells("A1:C1")
        sheet["B2"] = 0.312
        sheet["B2"].number_format = "0.0%"
        data = io.BytesIO()
        book.save(data)
        result = json.loads(
            render_preview(data.getvalue(), "book.xlsx", 1, layout=True).body
        )
        self.assertEqual(result["rows"][1][1], "31.2%")
        info = result["workbook"]
        self.assertEqual(info["merges"], [[0, 0, 1, 3]])
        self.assertEqual(
            info["styles"][str(info["ids"]["0,0"])]["backgroundColor"], "#AABBCC"
        )
        html = json.loads(
            render_preview(
                b"<h2>Title</h2><script>ignored</script>", "note.html", 1, layout=True
            ).body
        )
        self.assertEqual(html["html"], "<h2>Title</h2>")
        self.assertIn("script", html["text"])
