import { test } from "node:test";
import assert from "node:assert/strict";
import { questionHistory, withoutFile } from "../lib/chat-files.ts";

const chat = {
  title: "one.pdf",
  files: [
    { name: "one.pdf", digest: "a" },
    { name: "two.pdf", digest: "b" },
  ],
  indexed: true,
  messages: [{ role: "assistant", text: "Evidence from one.pdf" }],
};

test("removing an upload updates the index and isolates old evidence", () => {
  const next = { ...chat, ...withoutFile(chat, "one.pdf", "a") };
  assert.deepEqual(next.files, [chat.files[1]]);
  assert.equal(next.title, "two.pdf");
  assert.equal(next.indexed, false);
  assert.equal(next.messages.length, 1);
  assert.deepEqual(questionHistory(next), []);
  const latest = { role: "user", text: "What remains?" };
  assert.deepEqual(
    questionHistory({ ...next, messages: [...next.messages, latest] }),
    [latest],
  );
  const empty = withoutFile(next, "two.pdf", "b");
  assert.deepEqual(empty.files, []);
  assert.equal(empty.title, "New chat");
});

test("stale removal does not match a replacement and custom titles survive", () => {
  assert.equal(withoutFile(chat, "one.pdf", "b"), null);
  assert.equal(
    withoutFile({ ...chat, title: "Research" }, "one.pdf", "a").title,
    "Research",
  );
});

test("removal clears only the detached file's citation excerpts", () => {
  const evidence = [
    { file: "one.pdf", page: 1, quotes: ["Detached passage"] },
    { file: "two.pdf", page: 1, quotes: ["Remaining passage"] },
  ];
  const next = withoutFile(
    { ...chat, messages: [{ ...chat.messages[0], evidence }] },
    "one.pdf",
    "a",
  );
  assert.deepEqual(next.messages[0].evidence, [evidence[1]]);
  assert.equal(next.messages[0].text, chat.messages[0].text);
});
