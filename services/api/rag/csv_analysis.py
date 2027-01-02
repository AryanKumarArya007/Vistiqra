"""Translate requests to a bounded set of operations over indexed table cells."""

import re
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .citations import references, render
from .csv_lookup import _normal
from .listed_table import _cell, _cells, UNVERIFIED


CSV_PLAN = """
For any structured table use mode "calculate" for exact row and cell lookups,
statistics, sums, means, min/max,
counts, rankings, grouped comparisons and filtered lists, even when other
modes above would apply. Include table ID and a "calculation" object:
{"columns":["label"],"metrics":[["avg","cost"]],"where":[[["status","=","Active"],["cost",">",5]]],"sort":[[1,"desc"]],"limit":3}
Use exact column names from the selected table, never code or SQL.
For lookup questions put the requested output fields in columns, use where
for matching records and leave metrics empty. Titles and sheet names distinguish tables.
For conditions expressible by these operators always prefer calculate to filter.
Never invent filter values or omit constraints. Use filter only for semantic judgments.
columns: fields to display for individual records OR group keys if metrics
are present. For overall aggregates use []. For individual rankings use
the identity and numeric sort fields in columns and metrics [].
metrics: [operation,column] pairs. Operations avg,sum,min,max,count,distinct.
Use ["count","*"] for row count. Use all requested metrics.
where: OR of AND groups of [column,operator,value]. For A AND B use [[A,B]].
For (A OR B) AND C use [[A,C],[B,C]]. Operators = != > >= < <= contains.
Use actual categorical spellings from values, singular where applicable.
Use numeric thresholds in stored units. Preserve all conditions and negations.
sort: pairs [zero-based output index,"desc" or "asc"], indexing columns
followed by metrics. Rank by the requested metric, descending for highest.
limit: positive integer for top/bottom N or 1 for a single winner, else null.
Use [] for unused arrays. For unsupported calculations use mode
calculate with calculation null. For unrelated document requests keep original modes.
"""


def is_csv(table):
    return str(table.first.metadata.get("source_file")).lower().endswith(".csv")


def describe_csv(table):
    # Small categorical samples help disambiguate names without sending whole rows.
    values = [set() for _ in table.headers]
    for group in table.groups:
        for row in group[:100]:
            for bucket, (_, _, value) in zip(values, _cells(row)):
                if value and len(bucket) <= 12:
                    bucket.add(str(value))
    categories = {
        h: sorted(v)
        for h, v in zip(table.headers, values)
        if 0 < len(v) <= 12
        and sum(map(len, v)) <= 160
        and any(re.search("[a-zA-Z]", x) for x in v)
    }
    return dict(
        file=table.first.metadata["source_file"],
        title=table.title,
        sheet=table.first.metadata.get("sheet_name"),
        page=references([table.first])["DOC1"]["start_page"],
        columns=table.headers,
        values=categories,
    )


Condition = tuple[
    str, Literal["=", "!=", ">", ">=", "<", "<=", "contains"], str | int | float
]
Metric = tuple[Literal["sum", "avg", "count", "distinct", "min", "max"], str]


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    columns: list[str] = Field(max_length=64)
    metrics: list[Metric] = Field(max_length=32)
    where: list[list[Condition]] = Field(max_length=32)
    sort: list[tuple[int, Literal["asc", "desc"]]] = Field(max_length=32)
    limit: int | None = Field(gt=0, strict=True)


def _number(value):
    s = str(value).strip()
    if not re.fullmatch(
        r"[+-]?[$€£₹]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)%?", s
    ):
        raise ValueError("Expected a number")
    return Decimal(re.sub(r"[,€£₹$%]", "", s))


def _matches(value, op, target):
    if op == "contains":
        return _normal(target) in _normal(value)
    if op in ("=", "!="):
        equal = _normal(value) == _normal(target)
        if isinstance(target, (int, float)) and value:
            equal = _number(value) == _number(target)
        return equal if op == "=" else not equal
    if not value:
        return False
    a, b = _number(value), _number(target)
    return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]


def _aggregate(op, index, rows, origins):
    if index is None:
        return len(rows)
    # Count a vertically merged numeric cell once within each group.
    unique = {}
    for row in rows:
        if row[index]:
            source, position, anchors = origins[id(row)]
            unique[source, anchors.get(str(index), position)] = row[index]
    values = list(unique.values())
    if op == "count":
        return len(values)
    if op == "distinct":
        return len(set(values))
    if not values:
        return None
    nums = [_number(v) for v in values]
    if op == "avg":
        return sum(nums) / len(nums)
    return {"sum": sum, "min": min, "max": max}[op](nums)


def _display(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, Decimal):
        return format(value, ".6f").rstrip("0").rstrip(".")
    if re.fullmatch(r"https?://[^\s<>|]+", str(value)):
        return f"<{value}>"
    return _cell(value)


def _run(table, plan, evidence=None):
    headers = [_normal(h) for h in table.headers]

    def index(name):
        key = _normal(name)
        if not key or headers.count(key) != 1:
            raise ValueError("Missing or ambiguous column")
        return headers.index(key)

    keys = [index(c) for c in plan.columns]
    metrics = [
        (op, None if op == "count" and c == "*" else index(c)) for op, c in plan.metrics
    ]
    filters = [[(index(c), op, v) for c, op, v in group] for group in plan.where]
    labels = [table.headers[i] for i in keys]
    labels.extend(
        "row count" if i is None else f"{op} {table.headers[i]}" for op, i in metrics
    )
    if (
        not labels
        or any(not g or len(g) > 32 for g in filters)
        or any(i < 0 or i >= len(labels) for i, _ in plan.sort)
    ):
        raise ValueError("Invalid selection")
    rows = []
    sources = {}
    origins = {}
    total = 0
    for group_id, group in enumerate(table.groups):
        for number, doc in enumerate(group, 1):
            cells = _cells(doc)
            if (
                doc.metadata.get("row_number") != number
                or [h for _, h, _ in cells] != table.headers
            ):
                return UNVERIFIED
            total += 1
            row = [str(v).strip() for _, _, v in cells]
            if not filters or any(
                all(_matches(row[i], op, v) for i, op, v in g) for g in filters
            ):
                rows.append(row)
                sources[id(row)] = doc
                origins[id(row)] = (
                    group_id,
                    doc.metadata.get("source_row", number),
                    json.loads(doc.metadata.get("merge_origins", "{}")),
                )
    refs = references([group[0] for group in table.groups])
    citation = " ".join(dict.fromkeys(render(f"[{key}]", refs) for key in refs))
    summary = f"**{len(rows):,} of {total:,} rows matched** {citation}"
    if table.title == "Scanned table":
        summary += (
            "\n\nCalculated from scanned cells. Check the original for reading errors."
        )
    if filters:
        summary += "\n\n" + " OR ".join(
            "("
            + " AND ".join(
                f"{_cell(table.headers[i])} {op} {_cell(v)}" for i, op, v in g
            )
            + ")"
            for g in filters
        )
    if not rows:
        return summary

    if metrics:
        groups = defaultdict(list)
        for row in rows:
            groups[tuple(row[i] for i in keys)].append(row)
        output = [
            list(key) + [_aggregate(op, i, group, origins) for op, i in metrics]
            for key, group in groups.items()
        ]
        contributors = {id(out): group for out, group in zip(output, groups.values())}
    else:
        output = [[row[i] for i in keys] for row in rows]
        contributors = {id(out): [row] for out, row in zip(output, rows)}

    sort_keys = {}
    for i, direction in reversed(plan.sort):
        present = [r for r in output if r[i] not in (None, "")]
        missing = [r for r in output if r[i] in (None, "")]
        try:
            values = {
                id(r): _number(r[i]) if isinstance(r[i], str) else r[i] for r in present
            }
        except ValueError:
            if any(re.search(r"\d", str(r[i])) for r in present):
                raise
            values = {id(r): _normal(r[i]) for r in present}
        present.sort(key=lambda r: values[id(r)], reverse=direction == "desc")
        for r in present:
            sort_keys.setdefault(id(r), []).append((i, values[id(r)]))
        output = present + missing
    if plan.sort:
        summary += "\n\nSorted by " + ", ".join(
            f"{_cell(labels[i])} ({d})" for i, d in plan.sort
        )
    if plan.limit and plan.limit < len(output):
        summary += f" · Showing {plan.limit} of {len(output)}"
        if plan.sort and sort_keys.get(id(output[plan.limit - 1])) == sort_keys.get(
            id(output[plan.limit])
        ):
            summary += " · A tie at the cutoff was resolved in source order."
    lines = [
        summary,
        "",
        "| " + " | ".join(map(_cell, labels)) + " |",
        "|" + "---|" * len(labels),
    ]
    lines.extend(
        "| " + " | ".join(map(_display, row)) + " |" for row in output[: plan.limit]
    )
    if evidence is not None:
        columns = set(keys) | {i for _, i in metrics if i is not None}
        columns.update(i for group in filters for i, _, _ in group)
        by_page = {}
        for out in output[: plan.limit]:
            for row in contributors[id(out)]:
                doc = sources[id(row)]
                ref = references([doc])["DOC1"]
                page = ref["start_page"]
                entry = by_page.setdefault(
                    page,
                    dict(
                        file=ref["source_file"],
                        page=page,
                        rows=[],
                        columns=[table.headers[i] for i in sorted(columns)],
                    ),
                )
                entry["rows"].append(
                    doc.metadata.get("source_row", doc.metadata["row_number"])
                )
                if entry["file"].lower().endswith((".pdf", ".docx")):
                    entry.setdefault("quotes", []).extend(
                        row[i] for i in sorted(columns) if len(row[i]) >= 4
                    )
        evidence.extend(by_page.values())
    return "\n".join(lines)


def calculate(table, spec, evidence=None):
    if table is None:
        return "Which table should I use for this calculation?"
    try:
        return _run(table, Calculation.model_validate(spec), evidence)
    except (ValueError, InvalidOperation):
        return (
            "I couldn't verify this calculation. Please specify the table columns, "
            "numeric values and filters you want to use."
        )
