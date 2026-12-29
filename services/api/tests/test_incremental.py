import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

from rag.cache import cache_directory, file_key
from rag.vectors import CachedEmbeddings


class Incremental(TestCase):
    def test_config_and_filename(self):
        with patch.dict(os.environ, VISTIQRA_CACHE="../shared", AI_VISION_MODEL="a"):
            first = cache_directory()
            os.environ["AI_VISION_MODEL"] = "b"
            self.assertNotEqual(first, cache_directory())
        self.assertNotEqual(file_key("same", "a.txt"), file_key("same", "b.txt"))

    def test_only_embed_missing_passages_in_same_chat(self):
        model = Mock()
        vectors = CachedEmbeddings(model)
        model.embed_documents.side_effect = lambda texts: [
            [float(len(t))] * 1024 for t in texts
        ]
        with TemporaryDirectory() as tmp, patch("rag.vectors.event"):
            one, two = Path(tmp) / "one", Path(tmp) / "two"
            one.mkdir()
            two.mkdir()
            with patch("rag.vectors.VECTOR_DIR", one):
                previous = vectors.embed_documents(["original"])
                current = vectors.embed_documents(["new", "original"])
                self.assertEqual(current[1:], previous)
                model.embed_documents.assert_called_with(["new"])
            with patch("rag.vectors.VECTOR_DIR", two):
                vectors.embed_documents(["original"])
                model.embed_documents.assert_called_with(["original"])
                self.assertEqual(model.embed_documents.call_count, 3)
