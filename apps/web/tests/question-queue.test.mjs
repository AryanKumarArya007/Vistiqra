import { test } from "node:test";
import assert from "node:assert/strict";
import { applyStatus } from "../lib/client.ts";

const job = { id: "one", query: "Where?", progress: "Embedding" };
const original = { id: "a", job, messages: [] };
const complete = {
  id: "a",
  messages: [
    { role: "user", text: "Where?" },
    { role: "assistant", text: "Jaipur" },
  ],
};

test("a background answer updates only its original open chat", () => {
  const other = { id: "b", job, messages: [] };
  assert.equal(applyStatus(other, "a", "one", complete), other);
  assert.equal(applyStatus(null, "a", "one", complete), null);
  assert.equal(applyStatus(original, "a", "one", other), original);
  const result = applyStatus(original, "a", "one", complete);
  assert.equal(result, complete);
  assert.equal(applyStatus(result, "a", "one", complete), result);
});

test("late polling cannot overwrite a cancellation or replacement question", () => {
  const replacement = { ...original, job: { id: "second", query: "When?" } };
  assert.equal(applyStatus(replacement, "a", "one", complete), replacement);
  const cancelled = { ...original, job: undefined };
  assert.equal(applyStatus(cancelled, "a", "one", complete), cancelled);
});

test("reopened chats observe progress, completion and retryable failures", () => {
  const reopened = structuredClone(original);
  const answering = { ...original, job: { ...job, progress: "Answering" } };
  assert.equal(applyStatus(reopened, "a", "one", original), reopened);
  assert.equal(applyStatus(reopened, "a", "one", answering), answering);
  const failed = {
    ...original,
    job: undefined,
    failure: { query: "Where?", message: "Retry" },
  };
  assert.equal(applyStatus(answering, "a", "one", failed), failed);
});
