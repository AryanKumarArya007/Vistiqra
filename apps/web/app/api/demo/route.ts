import { python, Problem } from "@/lib/chats";

export const maxDuration = 300;
export async function POST(request: Request) {
  try {
    const origin = request.headers.get("origin");
    if (
      request.headers.get("content-type") !== "application/json" ||
      (origin &&
        origin !== new URL(process.env.BETTER_AUTH_URL || request.url).origin)
    )
      throw new Problem("Invalid request.", 403);
    const { query, history = [], warm } = await request.json();
    if (
      !warm &&
      (typeof query !== "string" ||
        !query.trim() ||
        query.length > 3000 ||
        !Array.isArray(history) ||
        history.length > 10 ||
        history.some(
          (m, i) =>
            !m ||
            m.role !== (i % 2 ? "assistant" : "user") ||
            typeof m.text !== "string" ||
            m.text.length > 3000,
        ))
    )
      throw new Problem("Invalid demo question.");
    // Only this fixed public corpus can be queried. No account or chat lookup.
    const result = await python(
      "demo",
      "000000000000000000000000",
      warm
        ? { prepare_only: true }
        : {
            query,
            history: history.map(
              ({ role, text }: { role: string; text: string }) => ({
                role,
                text,
              }),
            ),
          },
    );
    return Response.json(result, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    return Response.json(
      {
        error:
          e instanceof Problem
            ? e.message
            : "Live answers are unavailable. Try a suggested question.",
      },
      { status: e instanceof Problem ? e.status : 503 },
    );
  }
}
