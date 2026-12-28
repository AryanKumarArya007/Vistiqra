import unittest
from langchain_core.documents import Document
from rag.neighbors import parents, get_neighbor_stable_id, get_parent_page
from rag.citations import references, render
from rag.chunks import chunk_single_document
from rag.metadata import extract_metadata


class Regression(unittest.TestCase):
    def test_pages(self):
        doc = Document(
            page_content="Example. " * 500, metadata={"source_file": "A.pdf", "page": 2}
        )
        chunks = chunk_single_document(doc)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].metadata["start_page"], 3)
        self.assertEqual(
            get_parent_page(chunks[-1], parents(chunks)),
            max(chunks, key=lambda d: len(d.page_content)),
        )
        self.assertIn("[A.pdf | Page 3]", render("[DOC1]", references(chunks)))
        self.assertNotIn("[DOC9]", render("[DOC9]", {}))

    def test_neighbors(self):
        self.assertIsNone(get_neighbor_stable_id("abc::0", -1))
        self.assertIsNone(get_neighbor_stable_id("abc::table::0", 1))
        self.assertEqual(get_neighbor_stable_id("abc::1", -1), "abc::0")
        self.assertIsInstance(extract_metadata("Cost $15"), dict)
