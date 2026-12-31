from io import BytesIO
import unittest
import fitz
from openpyxl import Workbook
from uploads import pages


class UploadLimits(unittest.TestCase):
    def test_page_counts(self):
        with fitz.open() as pdf:
            pdf.new_page()
            pdf.new_page()
            self.assertEqual(pages("report.pdf", pdf.tobytes()), 2)
        out = BytesIO()
        workbook = Workbook()
        workbook.create_sheet()
        workbook.save(out)
        self.assertEqual(pages("tables.xlsx", out.getvalue()), 2)
        self.assertEqual(pages("notes.txt", b"a" * 3001), 2)

    def test_large_input(self):
        self.assertGreater(pages("notes.txt", b"a" * 10_000_001), 50)

    def test_invalid_input(self):
        for name, data in [
            ("../notes.txt", b"test"),
            ("example.py", b"print(1)"),
            ("empty.csv", b""),
            ("binary.txt", b"x\0"),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                pages(name, data)
