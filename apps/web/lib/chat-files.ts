import type { Chat } from "./chats";

export function withoutFile(chat: Chat, name: unknown, digest: unknown) {
  const files = chat.files.filter(
    (file) => file.digest !== digest || file.name !== name,
  );
  if (files.length === chat.files.length) return null;
  return {
    files,
    indexed: false,
    // Preserve the transcript but keep old evidence out of new model requests.
    historyStart: chat.messages.length,
    messages: chat.messages.map((m) =>
      m.evidence
        ? { ...m, evidence: m.evidence.filter((e) => e.file !== name) }
        : m,
    ),
    title: chat.title === name ? (files[0]?.name ?? "New chat") : chat.title,
  };
}

export function questionHistory(chat: Chat) {
  return chat.messages
    .slice(Math.max(chat.historyStart ?? 0, chat.messages.length - 20))
    .map((m) => ({ role: m.role, text: m.raw || m.text }));
}
