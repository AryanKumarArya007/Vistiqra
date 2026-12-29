import unittest
from langchain_core.documents import Document
from rag.continuations import continuations
from rag.context_retry import answer_with_fallback
from rag.citations import references
from rag.listed_table import listed_table


def row(page, number, name="guide.pdf", column="Area", table=1):
    return Document(
        page_content=f"{column}: item {page}.{number}",
        metadata=dict(
            source_file=name,
            start_page=page,
            type="table_row",
            stable_id=f"{name}::{page}::{table}::{number}",
            table_id=table,
            row_number=number,
            **{f"col_0_{column}": "item"},
        ),
    )


def text(page, number):
    return Document(
        page_content=f"paragraph {number}",
        metadata=dict(
            source_file="guide.pdf", start_page=page, stable_id=f"guide::{number}"
        ),
    )


class SplitPages(unittest.TestCase):
    def test_exact_section_list_includes_every_row_and_both_citations(self):
        heading = text(5, 1)
        heading.page_content = "6. Frontend: known functionality and test\nstatus\nOverview\nArea\nTest status"
        rows = [row(5, i) for i in range(4)] + [row(6, i) for i in range(5)]
        for i, item in enumerate(rows):
            item.metadata.update(
                col_0_Area=f"Area {i}", col_1_Test_status="Needs | review"
            )
        chunks = [heading, *rows]
        query = "list the Frontend: known functionality and test\nstatus"
        answer = listed_table(query, chunks)
        self.assertEqual(answer.count("[guide.pdf | Page 5]"), 4)
        self.assertEqual(answer.count("[guide.pdf | Page 6]"), 5)
        self.assertEqual(answer.count(r"Needs \| review"), 9)
        self.assertIn("Area 8", answer)
        self.assertIsNone(listed_table(query + " where verified", chunks))
        self.assertIsNone(listed_table("summarize the frontend", chunks))

    def test_frontend_table_from_either_page_and_retry(self):
        rows = [row(5, i) for i in range(4)] + [row(6, i) for i in range(5)]
        for hit in [text(5, 1), rows[0], rows[-1]]:
            parts = continuations([hit], rows)
            self.assertEqual(
                [m["start_page"] for m in references(parts).values()], [5, 6]
            )
            for item in rows:
                self.assertEqual(
                    sum(item.page_content in p.page_content for p in parts), 1
                )
            context = [*parts, hit, Document(page_content="z" * 20000)]

            def generate(query, docs, history):
                if docs is context:
                    error = RuntimeError()
                    error.status_code = 413
                    raise error
                return docs

            retry = answer_with_fallback(generate, "frontend", context, [hit], [])
            self.assertEqual(retry, [hit, *parts])

    def test_three_pages_no_duplicates_or_cross_file(self):
        rows = [row(i, 1) for i in (5, 6, 7)]
        parts = continuations(
            rows, rows + [row(8, 1, "other.pdf"), row(8, 1, column="Cost"), row(9, 1)]
        )
        self.assertEqual([d.metadata["start_page"] for d in parts], [5, 6, 7])

    def test_different_last_table_breaks_chain(self):
        rows = [row(5, 1), row(5, 1, column="Cost", table=2), row(6, 1)]
        self.assertEqual(continuations(rows, rows), [])

    def test_prose_keeps_adjacent_boundary_chunks(self):
        chunks = [text(5, 1), text(5, 2), text(6, 3), text(6, 4)]
        for i, j in [(1, 2), (2, 1)]:
            parts = continuations([chunks[i]], chunks)
            self.assertEqual([d.page_content for d in parts], [chunks[j].page_content])
        self.assertNotIn("continuation_for", chunks[1].metadata)
