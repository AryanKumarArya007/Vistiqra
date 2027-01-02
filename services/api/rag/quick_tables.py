"""Resolve complete, unambiguous questions against actual table fields and values."""

import re
from collections import defaultdict
from functools import cached_property

from .csv_analysis import calculate
from .csv_lookup import _normal
from .listed_table import _cells, verified_table
from .neighbors import get_dedup_key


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

    @cached_property
    def value_keys(self):
        keys = defaultdict(set)
        for group in self.table.groups:
            for row in group:
                for _, _, value in _cells(row):
                    if value and len(str(value)) <= 150:
                        key = _key(value)
                        if key:
                            keys[key].add(get_dedup_key(row))
        return keys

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


_FILLER = set(
    """
a an the this these those all tell show give me please can could you would do
what which who where when is was were are has have had of about on at with
for in from to by whose that and list find display get provide details detail
information info record records row rows entry entries status two three both
""".split()
)


def _mentions(text, value):
    return bool(value and f" {value} " in f" {text} ")


def exact_rows(query, lookups, evidence):
    """Select only complete rows. Leave aggregates and unresolved conditions to the planner."""
    q = _key(query)
    if re.search(
        r"\b(not|except|excluding|without|or|count|sum|total|average|mean|more|less|above|below|highest|lowest|rank|compare|many|why|before|after|top|bottom)\b",
        q,
    ) or any(c in query for c in "<>!="):
        return
    number = re.search(r"\b(?:table|tabl|tablr)\s+(\d+)\b", q)
    if number:
        q = q[: number.start()] + q[number.end() :]
    candidates = []
    for lookup in lookups:
        t = lookup.table
        if number and str(t.first.metadata.get("table_id")) != number[1]:
            continue
        title = re.sub(r"^\d+\s+", "", _key(t.title or ""))
        named = len(title.split()) >= 2 and _mentions(q, title)
        candidates.append((lookup, title, named))
    if any(named for _, _, named in candidates):
        candidates = [c for c in candidates if c[2]]
    results = []
    for lookup, title, named in candidates:
        table = lookup.table
        subject = _key((" " + q + " ").replace(" " + title + " ", " ") if named else q)
        if not subject:
            continue
        # Match whole cell values, longest first. Keep qualifiers like a second
        # city or product mandatory instead of quietly answering a simpler query.
        words = subject.split()
        allowed = set(_FILLER)
        for h in table.headers:
            for token in _key(h).split():
                allowed.update([token, token + "s"])
        if not (set(words) - allowed):
            continue
        values = lookup.value_keys
        required = []
        bindings = []
        i = 0
        while i < len(words):
            stop = next(
                (
                    j
                    for j in range(min(len(words), i + 12), i, -1)
                    if " ".join(words[i:j]) in values
                    and (j > i + 1 or words[i] not in allowed)
                ),
                None,
            )
            if stop:
                required.append(" ".join(words[i:stop]))
                # Resolve explicit column constraints even if two columns share a value.
                prefix = words[:i]
                if prefix and prefix[-1] in {"is", "are", "was", "were"}:
                    prefix = prefix[:-1]
                for size in range(min(6, len(prefix)), 0, -1):
                    field = lookup.field(" ".join(prefix[-size:]))
                    if field and (
                        field in lookup.values.get(required[-1], ())
                        or prefix[-1] in {"from", "to"}
                    ):
                        bindings.append((field, required[-1]))
                        break
                i = stop
            elif words[i] in allowed:
                i += 1
            else:
                break
        if i != len(words) or not required:
            continue
        if len(required) == 1 and required[0].isdigit() and not (number or named):
            continue
        matches = set.intersection(*(values[v] for v in required))
        if bindings:
            matches = {
                get_dedup_key(row)
                for group in table.groups
                for row in group
                if get_dedup_key(row) in matches
                and set(bindings).issubset({(h, _key(v)) for _, h, v in _cells(row)})
            }
        if not matches and len(required) > 1 and "and" in words:
            continue
        if len(matches) > 50:
            continue
        if matches or named or number or bindings:
            results.append((table, matches))
    if len(results) != 1:
        return
    table, matches = results[0]
    if not matches:
        return "I couldn't verify a single row matching all of those details."
    decisions = {
        get_dedup_key(row): get_dedup_key(row) in matches
        for group in table.groups
        for row in group
    }
    return verified_table(
        table.groups, table.headers, table.title or "Matching rows", decisions, evidence
    )
