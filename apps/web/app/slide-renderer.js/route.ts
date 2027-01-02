import { readFile } from "node:fs/promises";
import { join } from "node:path";

// A fixed public library asset. The presentation never passes through this route.
export const dynamic = "force-static";
export async function GET() {
  const code = await readFile(
    join(process.cwd(), "node_modules/pptx-preview/dist/pptx-preview.umd.js"),
    "utf8",
  );
  return new Response(code, {
    headers: {
      "Content-Type": "text/javascript; charset=utf-8",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
