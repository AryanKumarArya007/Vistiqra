import csv
import json
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from langchain_core.documents import Document
from rag.catalog import catalog
from rag.csv_lookup import csv_answer
from rag.sections import Sections


class Lookup(TestCase):
    @classmethod
    def setUpClass(cls):
        api = Path(__file__).resolve().parents[1]
        with ZipFile(api / "demo.zip") as z:
            docs = [Document(**d) for d in json.loads(z.read("chunks.json"))]
        cls.tables = catalog(docs, Sections(docs))
        with (api.parents[1] / "apps/web/public/demo/FIFA.csv").open(
            encoding="utf8"
        ) as f:
            cls.players = list(csv.DictReader(f))

    def test_different_phrasings_and_complete_roster(self):
        expected = [
            p["player_name"] for p in self.players if p["nationality"] == "Dutch"
        ]
        self.assertEqual(len(expected), 26)
        for question in [
            "list all the dutch players",
            "Who are the Dutch players?",
            "Show me players from the Netherlands",
            "List the names of all Dutch players",
        ]:
            with self.subTest(question=question):
                answer = csv_answer(question, self.tables)
                self.assertIn("[FIFA.csv | Page 1]", answer)
                self.assertEqual(
                    [line.split("|")[1].strip() for line in answer.splitlines()[4:]],
                    expected,
                )

    def test_counts_and_qualifiers(self):
        self.assertIn(
            "**17**", csv_answer("How many Italian players are there?", self.tables)
        )
        self.assertIn("**26**", csv_answer("Count South African players", self.tables))
        for q in [
            "list the fastest Dutch players",
            "list all Dutch players over 25",
            "who are the players",
            "what does the report say?",
        ]:
            self.assertIsNone(csv_answer(q, self.tables))

    def test_other_schema_and_repeated_rows(self):
        rows = [
            Document(
                page_content="",
                metadata=dict(
                    source_file="staff.csv",
                    type="table_row",
                    table_id=1,
                    start_page=0,
                    end_page=0,
                    row_number=i,
                    col_0_employee_id=key,
                    col_1_employee_name=name,
                    col_2_city=city,
                ),
            )
            for i, (key, name, city) in enumerate(
                [
                    ("1", "Ana", "New York"),
                    ("2", "Lea", "London"),
                    ("1", "Ana", "New York"),
                ],
                1,
            )
        ]
        tables = catalog(rows, Sections(rows))
        answer = csv_answer("Show all employees in New York", tables)
        self.assertEqual(answer.count("Ana"), 1)
        self.assertNotIn("Lea", answer)
        self.assertIsNone(csv_answer("Show all employees in New York", tables + tables))
