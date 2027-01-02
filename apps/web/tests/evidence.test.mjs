import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { examples } from "../app/demo/examples.ts";
import { focusFor, ranges, rectangles } from "../lib/evidence.ts";

test("all reviewed questions resolve to real words, rows or regions", () => {
  let count = 0;
  for (const source of examples) {
    for (const item of source.questions) {
      count++;
      const focus = focusFor(
        {
          text: item.answer,
          evidence: [{ file: source.file, page: item.page, ...item.evidence }],
        },
        source.file,
        "Page " + item.page,
      );
      if (source.file.endsWith(".pdf")) {
        const words = JSON.parse(
          readFileSync(
            new URL(
              "../public/demo-pages/" + source.file + "/" + item.page + ".json",
              import.meta.url,
            ),
            "utf8",
          ),
        );
        assert.ok(rectangles(words, focus).length, item.question);
        for (const quote of focus.quotes)
          assert.ok(
            rectangles(words, { ...focus, quotes: [quote] }).length,
            quote,
          );
      } else if (source.file.endsWith(".csv")) {
        const rows = readFileSync(
          new URL("../public/demo/" + source.file, import.meta.url),
          "utf8",
        )
          .trim()
          .split(/\r?\n/);
        assert.ok(focus.rows.length && focus.rows.every((r) => rows[r]));
        assert.ok(focus.columns.every((c) => rows[0].split(",").includes(c)));
      } else {
        assert.ok(
          focus.boxes.length &&
            focus.boxes.every(
              ([x, y, w, h]) =>
                x >= 0 &&
                y >= 0 &&
                w > 0 &&
                h > 0 &&
                x + w <= 100 &&
                y + h <= 100,
            ),
        );
      }
    }
  }
  assert.equal(count, 40);
});
test("matches only the selected attachment and page, including legacy answers", () => {
  const text =
    "Snow cover fell in April [A.pdf | Page 1]. Gas pressure was 80 kPa [B.pdf | Page 2].";
  const target = focusFor(
    {
      text,
      evidence: [
        { file: "B.pdf", page: 1, quotes: ["Snow cover fell in April"] },
      ],
    },
    "B.pdf",
    "Page 2",
  );
  assert.deepEqual(target.quotes, []);
  const source = "Snow cover fell in April. Gas pressure\nwas 80 kPa.";
  const [[a, b]] = ranges(source, target);
  assert.equal(source.slice(a, b), "Gas pressure\nwas 80 kPa");
  assert.deepEqual(ranges(source + source, target), []);
  assert.deepEqual(ranges(source), []);
});

test("Word citations preserve the exact table and physical row", () => {
  const file = "schedule.docx";
  const focus = focusFor(
    { text: "Result", evidence: [{ file, page: 1, table: 3, rows: [4, 5] }] },
    file,
    "Page 1",
  );
  assert.equal(focus.table, 3);
  assert.deepEqual(focus.rows, [4, 5]);
});
