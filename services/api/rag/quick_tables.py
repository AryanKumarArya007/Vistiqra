"""Resolve complete, unambiguous questions against actual table fields and values."""

import re
from collections import defaultdict
from functools import cached_property

from .csv_analysis import calculate
from .csv_lookup import _normal
from .listed_table import _cells


def _key(s):
    return " ".join(re.findall(r"\w+", _normal(s)))


class Lookup:
    def __init__(self, table):
        self.table = table
        self.fields = defaultdict(set)
        self.entities = {}
        for header in table.headers:
            label = _key(header)
            self.fields[label].add(header)
            self.fields[label + "s"].add(header)
            if label.endswith(" name"):
                entity = label[:-5]
                self.entities[entity] = header
                self.entities[entity + "s"] = header
            if " / " in header:
                self.fields[_key(header.split(" / ")[-1])].add(header)

    @cached_property
    def values(self):
        values = defaultdict(set)
        for group in self.table.groups:
            for row in group:
                for _, field, value in _cells(row):
                    if value and len(str(value)) <= 256:
                        values[_normal(value)].add(field)
        return values

    def field(self, label):
        matches = self.fields.get(_key(label), set())
        if len(matches) == 1:
            return next(iter(matches))

    def condition(self, text):
        # Exact value joins are only safe if one column owns that value.
        key = text.strip(" '\"")
        choices = self.values.get(key, set())
        if len(choices) == 1:
            return next(iter(choices)), "=", key
        for noun, field in self.entities.items():
            if key.startswith(noun + " "):
                value = key[len(noun) + 1 :].strip(" '\"")
                if field in self.values.get(value, ()):
                    return field, "=", value
        match = re.fullmatch(
            r"(.+?)\s*(>=|<=|>|<|=|!=| is | equals | contains | above | below | at least | at most )\s*(.+)",
            text,
        )
        if match and (field := self.field(match[1])):
            op = match[2].strip()
            op = {
                "is": "=",
                "equals": "=",
                "above": ">",
                "below": "<",
                "at least": ">=",
                "at most": "<=",
            }.get(op, op)
            value = match[3].strip(" '\"")
            if op in {">", "<", ">=", "<="} and not re.fullmatch(
                r"[+-]?[\d,.]+%?", value
            ):
                return
            if (
                op in {"=", "!=", "contains"}
                and re.search(r"\b(and|or)\b", value)
                and field not in self.values.get(value, ())
            ):
                return
            return field, op, value

    def parse(self, q):
        where = []
        parts = re.split(r" (?:where|with|for(?! each )|from|in) ", q, maxsplit=1)
        if len(parts) == 2 and parts[1] not in {
            "the file",
            "this sheet",
            "the sheet",
            "the spreadsheet",
            "the table",
            "this table",
            "this file",
            "the workbook",
        }:
            expr = parts[1]
            condition = self.condition(expr)
            if condition:
                where = [[condition]]
            else:
                conditions = [self.condition(c) for c in expr.split(" and ")]
                if not all(conditions):
                    return
                where = [conditions]
        subject = parts[0]
        columns, metrics, sort, limit = [], [], [], None
        count = re.fullmatch(
            r"(?:how many|count|number of|total number of) (?:the |all )?(.+?)(?: are there)?",
            subject,
        )
        metric = re.fullmatch(
            r"(sum|total|average|mean|avg|minimum|maximum|min|max)(?: of)? (.+?)(?: (?:by|per|for each) (.+))?",
            subject,
        )
        rank = re.fullmatch(r"(top|bottom) (\d+) (.+?) by (.+)", subject)
        if count:
            parts = re.split(r" (?:by|per|for each) ", count[1], maxsplit=1)
            name = parts[0]
            if len(parts) == 2:
                group = self.field(parts[1])
                if not group:
                    return
                columns = [group]
            if name in ("rows", "records", "entries", "data rows"):
                metrics = [("count", "*")]
            elif name in self.entities:
                metrics = [("distinct", self.entities[name])]
            elif (distinct := re.fullmatch(r"(?:unique|distinct) (.+)", name)) and (
                field := self.field(distinct[1])
            ):
                metrics = [("distinct", field)]
            else:
                return
        elif metric:
            field = self.field(metric[2])
            if not field:
                return
            if metric[3]:
                group = self.field(metric[3])
                if not group:
                    return
                columns = [group]
            op = {
                "average": "avg",
                "mean": "avg",
                "total": "sum",
                "minimum": "min",
                "maximum": "max",
            }.get(metric[1], metric[1])
            metrics = [(op, field)]
        elif rank:
            key = self.field(rank[3]) or self.entities.get(rank[3])
            field = self.field(rank[4])
            if not field or not key:
                return
            columns = [key, field]
            sort = [(1, "desc" if rank[1] == "top" else "asc")]
            limit = int(rank[2])
        else:
            subject = subject.removeprefix("all ")
            if subject in ("rows", "records", "entries") and where:
                columns = self.table.headers
            else:
                for label in re.split(r", | and ", subject):
                    field = self.field(label) or self.entities.get(label)
                    if not field:
                        return
                    columns.append(field)
        return dict(
            columns=columns, metrics=metrics, where=where, sort=sort, limit=limit
        )


def quick_answer(query, lookups, evidence):
    q = _normal(query).rstrip("?.!")
    q = re.sub(
        r"^(?:please )?(?:(?:can|could|would) you )?(?:show me|show|give me|list|tell me|what is|what are|what's|find|rank) (?:the )?",
        "",
        q,
    )
    # A sheet or table qualifier narrows the candidates before column matching.
    qualified = []
    for lookup in lookups:
        t = lookup.table
        for title in {t.title, t.first.metadata.get("sheet_name")}:
            if not title:
                continue
            target = re.escape(_normal(title))
            suffix = re.search(
                rf" (?:in|from|on) (?:the )?(?:sheet |table )?{target}(?: sheet| table)?$",
                q,
            )
            if suffix:
                qualified.append((lookup, q[: suffix.start()]))
                break
    matches = []
    for lookup, question in qualified or [(item, q) for item in lookups]:
        spec = lookup.parse(question)
        if spec:
            matches.append((lookup.table, spec))
    if len(matches) == 1:
        return calculate(*matches[0], evidence=evidence)
