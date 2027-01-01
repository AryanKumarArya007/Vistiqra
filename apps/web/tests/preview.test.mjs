import { test } from "node:test";
import assert from "node:assert/strict";
import { adjustBox, edges } from "../components/preview-geometry.ts";
const start = { left: 300, top: 100, width: 480, height: 400 };
test("dragging can cross the chat column and reach both viewport edges", () => {
  assert.deepEqual(adjustBox(start, "move", -500, 900, 1280, 720), {
    ...start,
    left: 0,
    top: 320,
  });
  assert.deepEqual(adjustBox(start, "move", 900, -500, 1280, 720), {
    ...start,
    left: 800,
    top: 0,
  });
});
test("opposite corners stay anchored and expansion reaches full size", () => {
  const first = adjustBox(start, "top-left", -310, -110, 1280, 720);
  assert.deepEqual(first, { left: 0, top: 0, width: 780, height: 500 });
  assert.deepEqual(adjustBox(first, "bottom-right", 1000, 1000, 1280, 720), {
    left: 0,
    top: 0,
    width: 1280,
    height: 720,
  });
});
test("every grip stays reachable when the viewport shrinks", () => {
  for (const edge of edges)
    for (const delta of [-1000, 1000]) {
      const r = adjustBox(start, edge, delta, delta, 375, 670);
      assert.ok(r.left >= 0 && r.top >= 0 && r.width >= 260 && r.height >= 160);
      assert.ok(r.left + r.width <= 375 && r.top + r.height <= 670);
    }
});
