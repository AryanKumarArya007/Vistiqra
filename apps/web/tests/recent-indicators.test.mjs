import { test } from "node:test";
import assert from "node:assert/strict";
import {
  hasUnreadElsewhere,
  recentIndicator,
  clearUnread,
} from "../lib/client.ts";

const row = { id: "a", title: "Notes", processing: false };

test("indexing and answering show a spinner, indexing alone never sets a dot", () => {
  const processing = { ...row, processing: true };
  assert.equal(recentIndicator(processing, { id: "b" }), "processing");
  assert.equal(
    recentIndicator(row, { id: "a", job: { progress: "Embedding" } }),
    "processing",
  );
  assert.equal(recentIndicator(row, null), null);
  assert.equal(
    recentIndicator({ ...processing, unreadAnswer: "old" }, null),
    "processing",
  );
});

test("an answer stays marked across reload until its own chat opens", () => {
  const a = { ...row, unreadAnswer: "a1" };
  const b = { ...row, id: "b", unreadAnswer: "b1" };
  const recent = JSON.parse(JSON.stringify([a, b]));
  assert.equal(recentIndicator(recent[0], { id: "b" }), "ready");
  assert.equal(recentIndicator(recent[0], { id: "a" }), null);
  const seen = clearUnread(recent, "a", "a1");
  assert.equal(recentIndicator(seen[0], null), null);
  assert.equal(recentIndicator(seen[1], null), "ready");
  assert.deepEqual(clearUnread(recent, "a", "older"), recent);
});

test("collapsed sidebar marks unread answers outside the current chat", () => {
  const rows = [
    { ...row, unreadAnswer: "1" },
    { ...row, id: "b", unreadAnswer: "2" },
  ];
  assert.equal(hasUnreadElsewhere(rows, row), true);
  const remaining = clearUnread(rows, "b", "2");
  assert.equal(hasUnreadElsewhere(remaining, row), false);
  assert.equal(hasUnreadElsewhere(remaining, null), true);
  assert.equal(
    hasUnreadElsewhere(clearUnread(remaining, "a", "1"), null),
    false,
  );
});
