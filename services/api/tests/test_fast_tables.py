import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from langchain_core.documents import Document
from rag.catalog import Table
from rag.csv_analysis import calculate
from rag.intent import plan
from rag.quick_tables import Lookup, quick_answer
from worker import Worker


def data(file="orders.xlsx", page=1):
    return [
        Document(
            page_content=f"{name} {units}",
            metadata=dict(
                source_file=file,
                start_page=page,
                end_page=page,
                table_id=1,
                stable_id=f"row{page}:{i}",
                type="table_row",
                row_number=i,
                source_row=i + 3,
                col_0_Product=name,
                col_1_Units=str(units),
                col_2_Zone=zone,
            ),
        )
        for i, (name, units, zone) in enumerate(
            [("Paper", 20, "North"), ("Cards", 10, "South"), ("Clips", 7, "North")], 1
        )
    ]


def table(file="orders.xlsx"):
    return Table("Inventory", ["Product", "Units", "Zone"], [data(file)])


class QuickTests(TestCase):
    def test_generic_lookups_and_math(self):
        for ext in ["xlsx", "pdf", "docx", "csv"]:
            index = Lookup(table("orders." + ext))
            for query, expected in [
                ("What is the zone for Cards?", "| South |"),
                (
                    "List product and units where zone is north and units >= 10",
                    "| Paper | 20 |",
                ),
                ("Total units by zone", "| North | 27 |"),
                ("average units for North", "| 13.5 |"),
                ("Top 2 products by units", "| Cards | 10 |"),
                ("How many rows are there?", "| 3 |"),
            ]:
                with self.subTest(ext=ext, q=query):
                    result = quick_answer(query, [index], [])
                    self.assertIn(expected, result)
                    if "Top" in query:
                        self.assertNotIn("Clips", result)

    def test_ambiguous_or_incomplete_questions_fall_through(self):
        index = Lookup(table())
        for query in [
            "Why were units higher?",
            "total units for last month",
            "units for North excluding Paper",
            "total units where zone is North or South",
        ]:
            self.assertIsNone(quick_answer(query, [index], []))
        self.assertIsNone(quick_answer("total units", [index, index], []))

    def test_table_name_disambiguates_same_headers(self):
        a, b = table(), table()
        b.title = "Backlog"
        b.groups[0][0].metadata["col_1_Units"] = "100"
        lookups = [Lookup(a), Lookup(b)]
        self.assertIsNone(quick_answer("total units", lookups, []))
        self.assertIn(
            "| 117 |", quick_answer("total units in the Backlog sheet", lookups, [])
        )
        self.assertIn(
            "| 37 |", quick_answer("sum of units from Inventory", lookups, [])
        )

    def test_page_and_row_offsets(self):
        evidence = []
        answer = quick_answer("units for Cards", [Lookup(table())], evidence)
        self.assertIn("[orders.xlsx | Page 2]", answer)
        self.assertEqual(evidence[0]["rows"], [5])
        self.assertEqual(evidence[0]["page"], 2)

    def test_cross_page_calculation_restarts_row_numbers_and_tracks_pages(self):
        t = table("a.pdf")
        t.groups.append(data("a.pdf", 2))
        evidence = []
        result = quick_answer("sum of units", [Lookup(t)], evidence)
        self.assertIn("| 74 |", result)
        self.assertEqual([e["page"] for e in evidence], [1, 2])
        self.assertIn("a.pdf | Page 2", result)

    def test_merged_numeric_anchor_is_summed_once(self):
        t = table()
        second = t.groups[0][1].metadata
        second["merge_origins"] = '{"1":4}'
        second["col_1_Units"] = "20"
        self.assertIn("| 27 |", quick_answer("total units", [Lookup(t)], []))

    def test_structured_planner_for_excel_word_and_pdf(self):
        for ext in ("docx", "pdf", "xlsx"):
            t = table("orders." + ext)
            model = Mock()
            model.invoke.return_value.content = json.dumps(
                dict(
                    mode="calculate",
                    table=0,
                    calculation=dict(
                        columns=["Product"],
                        metrics=[],
                        where=[[["Zone", "=", "North"], ["Units", ">", 9]]],
                        sort=[],
                        limit=None,
                    ),
                )
            )
            mode, chosen, spec, _ = plan(
                model, "northern products over nine", [], [(t, 1)]
            )
            self.assertEqual(mode, "calculate")
            self.assertIn("| Paper |", calculate(chosen, spec))
            model.invoke.assert_called_once()

    def test_open_saved_excel_without_models(self):
        with patch.dict(os.environ, AI_API_KEY="offline"):
            from rag import pipeline
        with TemporaryDirectory() as tmp, patch.object(
            pipeline, "dense_index"
        ) as dense, patch.object(pipeline, "plan") as planner, patch.object(
            pipeline, "reranker"
        ) as scorer:
            path = Path(tmp) / "chunks.json"
            path.write_text(
                json.dumps(
                    [
                        dict(page_content=d.page_content, metadata=d.metadata)
                        for d in data()
                    ]
                )
            )
            kb = pipeline.KnowledgeBase(snapshot=path)
            self.assertIn("| 37 |", kb.ask("total units", [])["text"])
            kb.close()
            dense.assert_not_called()
            planner.assert_not_called()
            scorer.assert_not_called()

    def test_answer_ignores_deferred_index_progress(self):
        w = Worker()
        w.pipe = Mock()
        w.pipe.recv.side_effect = [{"progress": "Embedding"}, {"text": "done"}]
        self.assertEqual(w.ask("test", []), {"text": "done"})
