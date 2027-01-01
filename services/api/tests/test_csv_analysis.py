"""Cross-check the embedded demo against the independent raw CSV."""

import csv
import json
import os
from pathlib import Path
from statistics import mean
from unittest import TestCase, skipUnless
from unittest.mock import Mock
from zipfile import ZipFile

from langchain_core.documents import Document
from rag.catalog import catalog, Table
from rag.csv_analysis import calculate, is_csv
from rag.intent import plan
from rag.sections import Sections


def spec(columns=(), metrics=(), where=(), sort=(), limit=None):
    return dict(columns=columns, metrics=metrics, where=where, sort=sort, limit=limit)


class Analysis(TestCase):
    @classmethod
    def setUpClass(cls):
        api = Path(__file__).resolve().parents[1]
        with ZipFile(api / "demo.zip") as z:
            docs = [Document(**d) for d in json.loads(z.read("chunks.json"))]
        cls.matches = [(t, 1) for t in catalog(docs, Sections(docs)) if is_csv(t)]
        with (api.parents[1] / "apps/web/public/demo/FIFA.csv").open(
            encoding="utf8"
        ) as f:
            cls.raw = list(csv.DictReader(f))

    def check_questions(self, model=None):
        def ask(question, calculation):
            planner = model or Mock()
            if model is None:
                planner.invoke.return_value.content = json.dumps(
                    dict(mode="calculate", table=0, calculation=calculation)
                )
            mode, table, result, _ = plan(planner, question, [], self.matches)
            self.assertEqual(mode, "calculate")
            answer = calculate(table, result)
            self.assertIn("[FIFA.csv | Page 1]", answer)
            return answer

        dutch = ("nationality", "=", "Dutch")
        age = ask(
            "What is the average age of Dutch players?",
            spec(metrics=[("avg", "age")], where=[[dutch]]),
        )
        self.assertIn(
            f"{mean(int(r['age']) for r in self.raw if r['nationality']=='Dutch'):.6f}",
            age,
        )

        minutes = ask(
            "How many minutes did Italian midfielders play in total?",
            spec(
                metrics=[("sum", "minutes played")],
                where=[
                    [("nationality", "=", "Italian"), ("position", "=", "Midfielder")]
                ],
            ),
        )
        expected = sum(
            int(r["minutes_played"])
            for r in self.raw
            if r["nationality"] == "Italian" and r["position"] == "Midfielder"
        )
        self.assertIn(f"| {expected} |", minutes)

        rank = ask(
            "Rank the top 5 players by player rating who played at least 60 minutes and are under 28.",
            spec(
                ["player name", "player rating"],
                where=[[("minutes played", ">=", 60), ("age", "<", 28)]],
                sort=[(1, "desc")],
                limit=5,
            ),
        )
        eligible = [
            r for r in self.raw if int(r["minutes_played"]) >= 60 and int(r["age"]) < 28
        ]
        best = sorted(eligible, key=lambda r: float(r["player_rating"]), reverse=True)[
            :5
        ]
        for line, player in zip(rank.splitlines()[-5:], best):
            self.assertIn(player["player_name"], line)
            self.assertIn(player["player_rating"], line)
        self.assertIn("tie", rank)

        teams = ask(
            "Which three teams have the highest average market value in EUR?",
            spec(["team"], [("avg", "market_value_eur")], sort=[(1, "desc")], limit=3),
        )
        averages = {
            team: mean(
                int(r["market_value_eur"]) for r in self.raw if r["team"] == team
            )
            for team in {r["team"] for r in self.raw}
        }
        for line, team in zip(
            teams.splitlines()[-3:],
            sorted(averages, key=averages.get, reverse=True)[:3],
        ):
            self.assertIn(f"| {team} | {averages[team]:.6f} |", line)

        older = ("age", ">=", 25)
        groups = ask(
            "Show the total goals and average age by position for Dutch or Spanish players aged 25 or older.",
            spec(
                ["position"],
                [("sum", "goals"), ("avg", "age")],
                [[dutch, older], [("nationality", "=", "Spanish"), older]],
            ),
        )
        for pos in {r["position"] for r in self.raw}:
            selected = [
                r
                for r in self.raw
                if r["position"] == pos
                and r["nationality"] in ("Dutch", "Spanish")
                and int(r["age"]) >= 25
            ]
            total = sum(int(r["goals"]) for r in selected)
            avg = round(mean(int(r["age"]) for r in selected), 6)
            self.assertIn(f"| {pos} | {total} | {avg} |", groups)

    def test_fifa_calculations(self):
        self.check_questions()

    @skipUnless(os.getenv("LIVE_CSV_TEST") == "1", "uses configured provider")
    def test_live_fifa_planner(self):
        from rag.models import llm

        self.check_questions(llm)

    def test_unrelated_schema_and_missing_values(self):
        docs = [
            Document(
                page_content="",
                metadata=dict(
                    source_file="store.csv",
                    type="table_row",
                    start_page=0,
                    end_page=0,
                    row_number=i,
                    col_0_Region=region,
                    col_1_Cost=price,
                ),
            )
            for i, (region, price) in enumerate(
                [("West", "$1,100"), ("West", ""), ("East", "-2.5"), ("East", "5")], 1
            )
        ]
        table = Table("", ["Region", "Cost"], [docs])
        result = calculate(
            table,
            spec(
                ["region"],
                [("avg", "cost"), ("count", "*"), ("count", "cost")],
                sort=[(1, "asc")],
            ),
        )
        self.assertIn("| East | 1.25 | 2 | 2 |\n| West | 1100 | 2 | 1 |", result)
        for invalid in [
            spec(["missing"]),
            spec(["cost"], sort=[(-1, "asc")]),
            spec(["cost"], where=[[]]),
            spec(metrics=[("avg", "region")]),
            spec(["cost"], limit=-1),
            dict(spec(["cost"]), sql="SELECT *"),
        ]:
            self.assertIn("couldn't verify", calculate(table, invalid))
        self.assertIn(
            "0 of 4", calculate(table, spec(["cost"], where=[[("cost", ">", 2000)]]))
        )
        docs.pop(1)
        self.assertIn("couldn't verify", calculate(table, spec(["cost"])))
