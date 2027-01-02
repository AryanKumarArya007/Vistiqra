import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import fitz
from langchain_core.documents import Document
from uploads import pages

with patch.dict(os.environ, AI_API_KEY="offline"):
    from rag import pdf, vectors
    from rag.pipeline import _requested_pages


class LongDocuments(unittest.TestCase):
    def test_thousand_native_pages(self):
        with tempfile.TemporaryDirectory() as tmp, fitz.open() as doc:
            path = Path(tmp) / "book.pdf"
            for n in range(1, 1001):
                doc.new_page().insert_text(
                    (50, 50), f"Unique field notes for record number {n}."
                )
            doc.save(path)
            self.assertEqual(pages(path.name, path.read_bytes()), 1000)
            doc.new_page()
            with self.assertRaisesRegex(ValueError, "1,000"):
                pages(path.name, doc.tobytes())
            with patch.object(pdf, "smart_image_to_text") as vision, patch.object(
                pdf.pdfplumber, "open"
            ) as plumber:
                result = pdf.load_pdf_with_ocr(str(path))
                vision.assert_not_called()
                plumber.assert_not_called()
            self.assertEqual(len(result), 1000)
            for n, page in enumerate(result, 1):
                self.assertEqual(page.metadata["page"], n - 1)
                self.assertIn(f"number {n}.", page.page_content)

    def test_interrupted_batch_reuses_saved_passages(self):
        docs = [
            Document(page_content=str(i), metadata={"stable_id": str(i)})
            for i in range(135)
        ]
        stored = set()
        store = Mock()
        store.get.side_effect = lambda ids, include: {
            "ids": list(stored.intersection(ids))
        }

        def add(batch, ids):
            self.assertLessEqual(len(ids), 64)
            self.assertFalse(stored.intersection(ids))
            self.assertEqual(ids, [d.page_content for d in batch])
            if len(stored) == 64:
                stored.update(ids[:2])
                raise RuntimeError("interrupted")
            stored.update(ids)

        store.add_documents.side_effect = add
        with patch.object(vectors, "report") as report:
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                vectors._add_batches(store, Mock(), docs)
            vectors._add_batches(store, Mock(), docs)
            report.assert_called_with("Indexed 135 of 135 passages")
        self.assertEqual(stored, set(map(str, range(135))))

    def test_page_scope(self):
        docs = [
            Document(
                page_content=str(i), metadata={"source_file": "A.pdf", "start_page": i}
            )
            for i in [1, 999, 1000, 1000]
        ]
        self.assertEqual(_requested_pages("What is on page 1000?", docs), docs[2:])
        self.assertEqual(_requested_pages("Summarize pages 999-1000.", docs), docs[1:])
        for query in (
            "Explain page 500",
            "Compare page 1 with the text on page 1000",
            "Explain pages 1-1000",
            "Explain page 999 and 1001",
        ):
            self.assertFalse(_requested_pages(query, docs))
        docs[0].metadata["source_file"] = "B.pdf"
        self.assertFalse(_requested_pages("Read page 1000", docs))
