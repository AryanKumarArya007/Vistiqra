import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

from rag.cache import cache_directory, file_key
from rag.vectors import CachedEmbeddings, DIMENSIONS


class Incremental(TestCase):
    def test_embedding_status_only_for_uncached_passages(self):
        model = Mock()
        model.embed_documents.return_value = [[0.0] * DIMENSIONS]
        vectors = CachedEmbeddings(model)
        with TemporaryDirectory() as tmp, patch("rag.vectors.VECTOR_DIR", tmp), patch(
            "rag.vectors.report"
        ) as report:
            vectors.embed_documents(["passage"])
            self.assertEqual(
                [call.args[0] for call in report.call_args_list],
                ["Embedding", "Building search index"],
            )
            report.reset_mock()
            vectors.embed_documents(["passage"])
            report.assert_not_called()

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
            [float(len(t))] * DIMENSIONS for t in texts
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

    def test_discard_legacy_vectors_and_encode_duplicate_text_only_once(self):
        model = Mock()
        cache = CachedEmbeddings(model)
        with TemporaryDirectory() as tmp, patch("rag.vectors.VECTOR_DIR", tmp):
            model.embed_documents.return_value = [[0.0] * 1024]
            cache.embed_documents(["same"])
            model.embed_documents.return_value = [[1.0] * DIMENSIONS]
            result = cache.embed_documents(["same", "same"])
            model.embed_documents.assert_called_with(["same"])
            self.assertEqual(result, [[1.0] * DIMENSIONS] * 2)
