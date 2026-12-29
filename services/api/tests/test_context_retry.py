import unittest
from unittest.mock import Mock
from langchain_core.documents import Document
from rag.citations import references, render
from rag.context_retry import answer_with_fallback


def rejected(status):
    error = RuntimeError("provider rejected request")
    error.status_code = status
    return error


class ContextRetry(unittest.TestCase):
    def setUp(self):
        self.source = Document(
            page_content="Job ID",
            metadata={"source_file": "job.docx", "start_page": 1, "end_page": 1},
        )
        self.large = Document(page_content="x" * 20000)
        self.args = (
            "role?",
            [self.large, self.source],
            [self.source, self.large],
            ["previous turn"],
        )

    def test_success_uses_original_order_and_history(self):
        generate = Mock(return_value="ok")
        self.assertEqual(answer_with_fallback(generate, *self.args), "ok")
        generate.assert_called_once_with("role?", self.args[1], self.args[3])

    def test_oversize_rebuilds_citations_from_best_hits(self):
        def generate(query, docs, history):
            if len(docs) > 1:
                raise rejected(413)
            self.assertEqual(history, self.args[3])
            return render("[DOC1]", references(docs))

        self.assertEqual(
            answer_with_fallback(generate, *self.args), "[job.docx | Page 1]"
        )

    def test_no_retries_for_other_errors(self):
        for status in (400, 401, 429, 503):
            with self.subTest(status=status):
                generate = Mock(side_effect=rejected(status))
                with self.assertRaises(RuntimeError):
                    answer_with_fallback(generate, *self.args)
                self.assertEqual(generate.call_count, 1)

    def test_only_one_retry(self):
        generate = Mock(side_effect=rejected(413))
        with self.assertRaises(RuntimeError):
            answer_with_fallback(generate, *self.args)
        self.assertEqual(generate.call_count, 2)
