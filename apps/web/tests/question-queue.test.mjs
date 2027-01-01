import { test } from "node:test";
import assert from "node:assert/strict";
import { answerWhenReady } from "../lib/client.ts";

test("a question waits for indexing and sends once", async () => {
  const { resolve, promise } = Promise.withResolvers();
  let submitted = 0;
  const turn = answerWhenReady(
    () => true,
    () => promise,
    async () => {
      submitted++;
      return { id: "original" };
    },
  );
  assert.equal(submitted, 0);
  resolve(true);
  assert.deepEqual(await turn, { id: "original" });
  assert.equal(submitted, 1);
});

test("switching, cancelling or failing indexing never sends the question", async () => {
  for (const ready of [false, true]) {
    let current = true;
    const turn = answerWhenReady(
      () => current,
      async () => {
        if (ready) current = false;
        return ready;
      },
      () => assert.fail("Unexpected submission"),
    );
    assert.equal(await turn, undefined);
  }
});

test("a worker handoff must finish before resubmission", async () => {
  const order = [];
  const reply = await answerWhenReady(
    () => true,
    async () => {
      order.push("prepare");
      return true;
    },
    async () => {
      order.push("ask");
      return order.length === 2 ? { pending: true } : { id: "same" };
    },
  );
  assert.deepEqual(order, ["prepare", "ask", "prepare", "ask"]);
  assert.equal(reply.id, "same");
});
