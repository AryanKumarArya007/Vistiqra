import { test } from "node:test";
import assert from "node:assert/strict";
import { pastedFiles } from "../lib/client.ts";

test("plain text pastes stay in the composer", () => {
  assert.deepEqual(
    pastedFiles({ files: [], items: [{ kind: "string" }] }, []),
    [],
  );
  assert.deepEqual(pastedFiles(null, []), []);
});
test("copied files and repeated screenshot names retain their contents", async () => {
  const pdf = new File(["doc"], "report.pdf");
  const png = new File(["picture"], "image.png", { type: "image/png" });
  const files = pastedFiles({ files: [pdf, png, png] }, [
    { name: "IMAGE.PNG" },
  ]);
  assert.deepEqual(
    files.map((f) => f.name),
    ["report.pdf", "image (2).png", "image (3).png"],
  );
  assert.equal(files[0], pdf);
  assert.equal(files[1].type, "image/png");
  assert.equal(await files[1].text(), "picture");
});
test("paste can read image items without a file list", () => {
  const files = pastedFiles(
    {
      files: [],
      items: [
        {
          kind: "file",
          getAsFile: () => new File(["img"], "", { type: "image/png" }),
        },
      ],
    },
    [],
  );
  assert.equal(files[0].name, "image.png");
});
