import { test } from "node:test";
import assert from "node:assert/strict";
import { formatAnswer } from "../lib/answer.ts";

test("deduplicates a single source and removes redundant bibliography", () => {
  const result = formatAnswer(
    "One [Notes.pdf | Page 7]. Two [Notes.pdf | Page 7] .\n\n**Source:** [Notes.pdf | Page 7]",
  );
  assert.equal(result.markdown, "One. Two.");
  assert.deepEqual(result.sources, [{ file: "Notes.pdf", page: "Page 7" }]);
});

test("table citations keep the right columns and page order", () => {
  const result = formatAnswer(
    "| Cost | $40 [A.pdf | Page 8] |\n| Limit | 7 [B.pdf | Pages 2-4] |",
  );
  assert.equal(result.markdown.match(/\|/g).length, 6);
  assert.equal(result.sources[1].page, "Pages 2-4");
  assert.match(result.markdown, /#vistiqra-ref-2/);
});

test("keeps Markdown links and does not invent references", () => {
  const text = "[Read](https://example.com) or see [Page 7].";
  assert.deepEqual(formatAnswer(text), { markdown: text, sources: [] });
  assert.deepEqual(formatAnswer("Answer [Page unavailable]").sources, [
    { file: "", page: "Page unavailable" },
  ]);
});

test("preserves punctuation and brackets in source filenames", () => {
  const file = "AI – 代理 [final] & 100% | 🧪.xlsx";
  const result = formatAnswer("Found [" + file + " | Page 1].");
  assert.deepEqual(result.sources, [{ file, page: "Page 1" }]);
  assert.equal(result.markdown, "Found.");
});
