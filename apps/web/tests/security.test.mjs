import { test } from "node:test";
import assert from "node:assert/strict";
import { readAction, cronAuthorized } from "../lib/request-guard.ts";
import { ticket, verify } from "../lib/tickets.ts";

const req = (body, headers = {}) =>
  new Request("https://example.test/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json", ...headers },
    body,
  });

test("chat and demo validate origin, actual bytes and JSON shape", async () => {
  assert.deepEqual(await readAction(req('{"op":"init"}')), { op: "init" });
  for (const [body, headers, status] of [
    ["{}", { origin: "https://elsewhere.invalid" }, 403],
    ["{}", { "sec-fetch-site": "cross-site" }, 403],
    ["{}", { "content-type": "text/plain" }, 415],
    ["a".repeat(262145), {}, 413],
    ["null", {}, 400],
    ["[]", {}, 400],
    ["{", {}, 400],
  ])
    assert.equal((await readAction(req(body, headers))).status, status);
});

test("cleanup requires its own credential", () => {
  process.env.CRON_SECRET = "offline";
  assert.equal(cronAuthorized(req("")), false);
  assert.equal(
    cronAuthorized(req("", { authorization: "Bearer offline" })),
    true,
  );
  assert.equal(
    cronAuthorized(req("", { authorization: "Bearer invalid" })),
    false,
  );
});

test("dispatch and receipt permissions stay scoped to operation and chat", () => {
  process.env.SERVICE_SECRET = "offline".repeat(6);
  const id = "0".repeat(24);
  const value = ticket("dispatch", id);
  assert.ok(verify(value, "dispatch", id));
  assert.equal(verify(value, "receipt", id), undefined);
  assert.equal(verify(value, "dispatch", "a".repeat(24)), undefined);
});
