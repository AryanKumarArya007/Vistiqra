import { timingSafeEqual } from "node:crypto";

export function cronAuthorized(request: Request) {
  const secret = process.env.CRON_SECRET;
  if (!secret?.trim()) return false;
  const actual = Buffer.from(request.headers.get("authorization") ?? "");
  const expected = Buffer.from("Bearer " + secret);
  return actual.length === expected.length && timingSafeEqual(actual, expected);
}

// Chat metadata only. Binary documents go directly to the signed upload route.
export async function readAction(request: Request) {
  const fail = (status: number) =>
    Response.json({ error: "Invalid request." }, { status });
  const site = request.headers.get("sec-fetch-site");
  const origin = request.headers.get("origin");
  if (
    site === "cross-site" ||
    (origin &&
      origin !== new URL(process.env.BETTER_AUTH_URL || request.url).origin)
  )
    return fail(403);
  if (
    request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !==
    "application/json"
  )
    return fail(415);
  const limit = 256 * 1024;
  if (Number(request.headers.get("content-length")) > limit) return fail(413);
  const reader = request.body?.getReader();
  if (!reader) return fail(400);
  try {
    let length = 0;
    const parts: Uint8Array[] = [];
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > limit) {
        void reader.cancel().catch(() => {});
        return fail(413);
      }
      parts.push(value);
    }
    const body = JSON.parse(
      new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(parts)),
    );
    if (!body || typeof body !== "object" || Array.isArray(body))
      return fail(400);
    return body as Record<string, unknown>;
  } catch {
    return fail(400);
  } finally {
    reader.releaseLock();
  }
}
