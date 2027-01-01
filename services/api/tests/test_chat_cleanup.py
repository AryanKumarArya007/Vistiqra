"""Regression coverage for chat-scoped cleanup and indexing handoff."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import storage
from worker import Worker


class Cleanup(unittest.TestCase):
    def test_delete_isolated_versions_and_remote_prefix(self):
        a, b = "a" * 24, "b" * 24
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            storage, "ROOT", Path(tmp)
        ), patch.object(storage, "BUCKET", "test"), patch.object(storage, "hub") as hub:
            for chat in [a, b]:
                for file in [
                    "uploads/file",
                    "shared/hash/vectors/abc.json",
                    "old/chroma_db_multi_docs/chroma.sqlite3",
                    "new/chunks.json",
                ]:
                    path = Path(tmp, chat, file)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("stored")
            obj = lambda key: SimpleNamespace(path=key, size=10)
            hub.list_bucket_tree.side_effect = [
                [
                    obj(a + "/uploads/file"),
                    obj(b + "/uploads/file"),
                    obj(a + "1/chunks.json"),
                ],
                [],
                [],
            ]
            storage.erase(a)
            storage.erase(a)
            self.assertFalse(Path(tmp, a).exists())
            self.assertEqual(
                len([p for p in Path(tmp, b).rglob("*") if p.is_file()]), 4
            )
            hub.batch_bucket_files.assert_called_once_with(
                "test", delete=[a + "/uploads/file"]
            )
            with self.assertRaises(ValueError):
                storage.erase("../" + b)

    def test_unfinished_remote_cleanup_is_retried(self):
        chat = "c" * 24
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            storage, "ROOT", Path(tmp)
        ), patch.object(storage, "BUCKET", "test"), patch.object(storage, "hub") as hub:
            hub.list_bucket_tree.return_value = [
                SimpleNamespace(path=chat + "/generation", size=1)
            ]
            with self.assertRaises(OSError):
                storage.erase(chat)

    def test_only_abandoned_extraction_yields(self):
        with patch("worker.time.monotonic", return_value=120), patch(
            "worker.get_context"
        ) as context:
            context.return_value.Pipe.return_value = (Mock(), Mock())
            for status, requested, should_yield in [
                ("Waiting for vision capacity", 80, True),
                ("Analyzing visual details", 118, False),
                ("Embedding", 80, False),
            ]:
                w = Worker()
                w.folder = Path("old")
                w.status = status
                w.last_progress = 110
                w.last_requested = requested
                w.pipe = Mock()
                w.pipe.poll.return_value = False
                w.process = old = Mock()
                old.is_alive.return_value = False
                self.assertFalse(w.start(Path("new")))
                self.assertEqual(old.terminate.called, should_yield)
                self.assertEqual(w.folder, Path("new" if should_yield else "old"))
