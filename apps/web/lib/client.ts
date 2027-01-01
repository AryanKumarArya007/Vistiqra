import type { Evidence } from "./evidence";
export type Chat = {
  id: string;
  title: string;
  expires?: string;
  guest: boolean;
  cleanupPending?: boolean;
  files: {
    name: string;
    size: number;
    pages: number;
    digest: string;
    fromMessage?: number;
  }[];
  messages: {
    role: "user" | "assistant";
    text: string;
    evidence?: Evidence[];
  }[];
};
export async function action(op: string, data: object = {}) {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ op, ...data }),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok || !payload)
    throw Error(payload?.error || "Connection interrupted. Try again.");
  return payload;
}
export async function attach(file: File, id: string) {
  const hash = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  const digest = Array.from(new Uint8Array(hash), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  const { url, token } = await action("upload", {
    name: file.name,
    size: file.size,
    id,
    digest,
  });
  const response = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/octet-stream",
    },
    body: file,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload?.receipt)
    throw Error(
      payload?.detail || "Document service unavailable. Please retry.",
    );
  return action("attach", { id, receipt: payload.receipt });
}

// Reuse the upload's preparation promise. A worker switch can also return
// pending between the ready check and the request, before any turn is saved.
export async function answerWhenReady(
  current: () => boolean,
  prepare: () => Promise<boolean>,
  submit: () => Promise<Chat | { pending: true }>,
) {
  while (current()) {
    if (!(await prepare()) || !current()) return;
    const result = await submit();
    if (!current()) return;
    if (!("pending" in result)) return result;
  }
}
