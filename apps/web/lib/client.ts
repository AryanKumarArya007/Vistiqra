import type { Evidence } from "./evidence";
export type RecentChat = {
  id: string;
  title: string;
  processing: boolean;
  unreadAnswer?: string;
};
export type Chat = {
  unreadAnswer?: string;
  id: string;
  title: string;
  expires?: string;
  guest: boolean;
  cleanupPending?: boolean;
  indexed: boolean;
  job?: { id: string; progress: string; query?: string };
  failure?: { message: string; query?: string };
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
    keepalive: op === "ask" || op === "attach" || op === "seen",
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

// A status response can arrive after the user opens another chat or cancels.
export function applyStatus(
  current: Chat | null,
  id: string,
  job: string,
  next: Chat,
) {
  if (current?.id !== id || next.id !== id || current.job?.id !== job)
    return current;
  if (next.job?.id === job && next.job.progress === current.job.progress)
    return current;
  return next;
}

export function recentIndicator(row: RecentChat, active: Chat | null) {
  if (row.id === active?.id) return active.job ? "processing" : null;
  if (row.processing) return "processing";
  return row.unreadAnswer ? "ready" : null;
}

export function hasUnreadElsewhere(rows: RecentChat[], active: Chat | null) {
  return rows.some((row) => row.id !== active?.id && !!row.unreadAnswer);
}

export function clearUnread(rows: RecentChat[], id: string, answer: string) {
  return rows.map((row) =>
    row.id === id && row.unreadAnswer === answer
      ? { ...row, unreadAnswer: undefined }
      : row,
  );
}
