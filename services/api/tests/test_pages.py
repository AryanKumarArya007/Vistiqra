import unittest
from threading import Barrier
from pathlib import Path
from rag.page_queue import ordered_pages


class Pages(unittest.TestCase):
    def test_overlapping_work_and_order(self):
        barrier = Barrier(2)
        paths = []

        def analyze(path):
            paths.append(path)
            barrier.wait(5)
            return Path(path).read_bytes().decode()

        pages = [
            (0, "has text", True, b"first"),
            (1, "", False, b"second"),
            (2, "third", False, None),
        ]
        result = list(ordered_pages(pages, analyze))
        self.assertEqual([x[-1] for x in result], ["first", "second", "third"])
        self.assertEqual(len(set(paths)), 2)
        self.assertFalse(any(Path(p).exists() for p in paths))

    def test_failure_propagates(self):
        def fail(path):
            raise TimeoutError()

        with self.assertRaises(TimeoutError):
            list(ordered_pages([(0, "", True, b"image")], fail))
