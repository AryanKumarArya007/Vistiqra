import unittest
from langchain_core.documents import Document
from rag.citations import references, render


class PageReferences(unittest.TestCase):
    sources = {
        "DOC1": dict(source_file="report.pdf", start_page=7, end_page=7),
        "DOC5": dict(source_file="notes.pdf", start_page=2, end_page=4),
    }

    def test_model_formats(self):
        for marker in (
            "【DOC1】",
            "[DOC1]",
            "［doc 1］",
            "(DOC1)",
            "DOC1",
            "[**DOC1**]",
            r"\[DOC1\]",
        ):
            with self.subTest(marker=marker):
                self.assertEqual(
                    render("Answer " + marker + ".", self.sources),
                    "Answer [report.pdf | Page 7].",
                )

    def test_groups_and_ranges(self):
        for marker in (
            "[DOC1, DOC5]",
            "【DOC1、DOC5】",
            "[DOC1, 5]",
            "[DOC1 DOC5]",
            "[DOC1; DOC1; DOC5]",
        ):
            self.assertEqual(
                render(marker, self.sources),
                "[report.pdf | Page 7] [notes.pdf | Pages 2-4]",
            )

    def test_no_guesses_or_url_rewrites(self):
        self.assertEqual(render("【DOC55】", self.sources), "[Page unavailable]")
        original = "DOC1.pdf https://example.com/DOC1 [report.pdf | Page 7]"
        self.assertEqual(render(original, self.sources), original)

    def test_table_pages(self):
        for filename, page in [("list.csv", 0), ("report.xlsx", 0), ("report.pdf", 1)]:
            doc = Document(
                page_content="line",
                metadata=dict(
                    type="table_row",
                    source_file=filename,
                    start_page=page,
                    end_page=page,
                ),
            )
            self.assertEqual(
                render("【DOC1】", references([doc])), f"[{filename} | Page 1]"
            )
