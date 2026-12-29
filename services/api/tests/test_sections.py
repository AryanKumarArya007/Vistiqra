from unittest import TestCase
from langchain_core.documents import Document
from rag.sections import Sections
from rag.catalog import catalog, match_tables, previous_table
from unittest.mock import Mock
import json
from rag.intent import plan, table_answer
from rag.catalog import Table
from rag.listed_table import verified_table, UNVERIFIED


def part(n, text, file="a.pdf"):
    return Document(
        page_content=text,
        metadata=dict(
            source_file=file, start_page=n, stable_id=f"{file}::{n}", chunk_id=n
        ),
    )


class Structure(TestCase):
    def test_previous_table_stays_available_outside_shortlist(self):
        tables = [
            Table(f"Fees {i}", ["Name"], [[part(i, "Terms")]]) for i in range(1, 7)
        ]
        last = tables[-1]
        history = [
            dict(role="assistant", text="### Fees 6\n\n| item [a.pdf | Page 6] |")
        ]
        previous = previous_table(history, tables)
        self.assertIs(previous, last)
        scorer = Mock()
        scorer.predict.return_value = [6, 5, 4, 3, 2, 1]
        matches = match_tables("Summarize that", tables, scorer, previous)
        self.assertIs(matches[-1][0], last)
        assistant = Mock()
        assistant.invoke.return_value.content = '{"mode":"summary","table":4}'
        self.assertIs(
            plan(assistant, "Summarize that", history, matches, previous)[1], last
        )
        self.assertEqual(
            json.loads(assistant.invoke.call_args.args[0][1][1])["previous_table_id"], 4
        )
        self.assertIsNone(previous_table(history, tables[:-1]))

    def test_filter_is_checked_over_all_batches(self):
        groups = []
        for n in [1, 2]:
            rows = []
            for i in range(20):
                row = part(n, f"Weight: {len(groups)*20+i}")
                row.metadata.update(
                    row_number=i + 1,
                    col_0_Weight=str(len(groups) * 20 + i),
                    stable_id=f"{n}:{i}",
                )
                rows.append(row)
            groups.append(rows)
        table = Table("Cargo", ["Weight"], groups)

        def classify(messages):
            data = json.loads(messages[1][1])
            return Mock(
                content=json.dumps([int(r.split()[-1]) > 27 for r in data["rows"]])
            )

        model = Mock()
        model.invoke.side_effect = classify
        answer = table_answer(model, table, "Which exceed 27?", "Weight > 27")
        self.assertEqual(model.invoke.call_count, 2)
        self.assertEqual(answer.count("Page 2"), 12)
        self.assertNotIn("Page 1", answer)
        self.assertNotIn("| 27 ", answer)
        model.invoke.side_effect = None
        model.invoke.return_value.content = "[true]"
        self.assertEqual(
            table_answer(model, table, "Which exceed 27?", "Weight > 27"), UNVERIFIED
        )

    def test_intent_validation_and_followup(self):
        model = Mock()
        table = Table("Fees", ["Name"], [[part(1, "Terms")]])
        prior = [{"role": "user", "text": "Show current fees"}]
        for mode, index, condition, expected in [
            ("all", 0, "", "all"),
            ("filter", 0, "Cost < 15", "filter"),
            ("summary", 0, "", "summary"),
            ("other", 0, "", None),
            ("all", 5, "", None),
            ("all", 0, "Only approved", None),
            ("filter", 0, "", None),
        ]:
            model.invoke.return_value.content = json.dumps(
                dict(
                    mode=mode,
                    table=index,
                    condition=condition,
                    queries=["cost", "charge"],
                )
            )
            actual, _, _, queries = plan(model, "And those?", prior, [(table, 2)])
            self.assertEqual(actual, expected)
            self.assertEqual(queries, ["cost", "charge"])
            self.assertIn("Show current fees", model.invoke.call_args.args[0][1][1])

    def test_coverage_is_by_identity_not_unique_values(self):
        rows = [part(i, "same") for i in (1, 2)]
        for i, row in enumerate(rows):
            row.metadata.update(col_0_Name="same", row_number=i + 1)
        self.assertEqual(verified_table([rows], ["Name"], "Roster").count("| same"), 2)
        self.assertEqual(
            verified_table([rows], ["Name"], "Roster", {"a.pdf::1": True}), UNVERIFIED
        )
        self.assertEqual(
            verified_table([[rows[0], rows[0]]], ["Name"], "Roster"), UNVERIFIED
        )
        rows[1].metadata["row_number"] = 4
        self.assertEqual(verified_table([rows], ["Name"], "Roster"), UNVERIFIED)

    def test_follow_section_in_both_directions(self):
        docs = [
            part(1, "## Travel\nFirst"),
            part(2, "Middle"),
            part(3, "Final\n## Refunds\nExclude"),
            part(4, "Separate"),
        ]
        index = Sections(docs)
        result = index.expand([docs[1]], [])
        self.assertEqual(
            [x.page_content for x in result], ["## Travel\nFirst", "Final"]
        )
        self.assertEqual(index.expand([docs[1]], [], budget=2), [])
        self.assertEqual(index.expand([docs[1]], result), [])

    def test_table_semantics(self):
        docs = [
            part(1, "## Freight\nDestination\nPrice"),
            part(2, "## Seats\nSeat\nCount"),
        ]
        for i, name in enumerate(["Destination", "Seat"], 1):
            row = part(i, "sample")
            row.metadata.update(
                type="table_row",
                table_id=1,
                stable_id=f"row{i}",
                **{f"col_0_{name}": "sample"},
            )
            docs.append(row)
        tables = catalog(docs, Sections(docs))
        model = Mock()
        model.predict.return_value = [-1, 4]
        best = match_tables("Where can we sit?", tables, model)[0][0]
        self.assertEqual(best.title, "Seats")
        self.assertIn("Seat", best.description())

    def test_sections_across_pages(self):
        docs = [
            part(1, "## Travel policy\nBookings"),
            part(2, "Expenses"),
            part(3, "2. Returns\nRefunds"),
            part(4, "Unrelated", "b.pdf"),
        ]
        index = Sections(docs)
        self.assertEqual(index.passage(docs[1]), "Travel policy\nExpenses")
        self.assertEqual(index.title(docs[2]), "2. Returns")
        self.assertEqual(index.title(docs[3]), "")
        self.assertEqual(docs[1].page_content, "Expenses")
