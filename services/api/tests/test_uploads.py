from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib
import jwt
import time
import os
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

    def test_original_names_survive_staging_and_extraction(self):
        import main
        import storage
        from attachment_storage import version

        with patch.dict(os.environ, AI_API_KEY="offline"):
            from rag import loaders, vision
        sheet = Workbook()
        sheet.active.append(["Product", "Total"])
        sheet.active.append(["Tools", 42])
        out = BytesIO()
        sheet.save(out)
        name = "Building AI Agents – Hackathon _ IndiaMART 2026 .xlsx"
        examples = {
            name: out.getvalue(),
            "नोट्स 🏆 [完成] #1 & 100% + (é)!.txt": b"hello",
            "Quarter: 1? * | " + "x" * 300 + ".csv": b"City,Score\nJaipur,15",
            "CON.txt": b"word",
            ".draft.txt": b"draft",
        }
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            chat = "a" * 24
            key = "k" * 40
            self.enterContext(patch.object(main, "ROOT", root))
            self.enterContext(patch.object(storage, "BUCKET", None))
            self.enterContext(
                patch.dict(os.environ, AI_API_KEY="offline", SERVICE_SECRET=key)
            )
            self.enterContext(patch.object(main.worker, "start", return_value=False))
            files = []
            for filename, data in examples.items():
                self.assertEqual(pages(filename, data), 1)
                digest = hashlib.sha256(data).hexdigest()
                result = main.save(
                    dict(
                        chat=chat, name=filename, digest=digest, exp=time.time() + 100
                    ),
                    data,
                )
                receipt = jwt.decode(result["receipt"], key, algorithms=["HS256"])
                self.assertEqual(receipt["file"]["name"], filename)
                files.append(receipt["file"])
            folder = root / chat / version(files)
            self.assertTrue(
                main.process_question({"files": files, "prepare_only": True}, chat)[
                    "pending"
                ]
            )
            with patch.object(loaders, "DOC_CACHE_DIR", tmp), patch.object(
                vision, "PAGE_CACHE_DIR", tmp
            ):
                before = len(loaders.table_documents)
                try:
                    for _ in range(2):
                        docs = loaders.load_folder(folder / "mydir", strict=True)
                        self.assertEqual(
                            {d.metadata["source_file"] for d in docs}, set(examples)
                        )
                    rows = loaders.table_documents[before:]
                    self.assertTrue(
                        any(
                            r.metadata["source_file"] == name and "42" in r.page_content
                            for r in rows
                        )
                    )
                finally:
                    del loaders.table_documents[before:]

    def test_large_input(self):
        self.assertGreater(pages("notes.txt", b"a" * 10_000_001), 50)

    def test_invalid_input(self):
        for name, data in [
            ("../notes.txt", b"test"),
            (r"..\notes.txt", b"test"),
            ("bad\0name.txt", b"test"),
            ("example.py", b"print(1)"),
            ("empty.csv", b""),
            ("binary.txt", b"x\0"),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                pages(name, data)
