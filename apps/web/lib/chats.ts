import { ObjectId, MongoServerError } from "mongodb";
import type { Evidence } from "./evidence";
import { createHash } from "node:crypto";
import { connect } from "./auth";
import { ticket } from "./tickets";
const number = (name: string, n: number) => Number(process.env[name]) || n;
export const limits = {
  saved: number("MAX_CHATS", 10),
  guest: number("GUEST_QUESTIONS", 10),
  user: number("ACCOUNT_QUESTIONS", 30),
  daily: number("DAILY_QUESTIONS", 200),
  uploads: number("DAILY_UPLOADS", 60),
};
export type Attachment = {
  name: string;
  size: number;
  pages: number;
  digest: string;
  fromMessage?: number;
};
export type Message = {
  role: "user" | "assistant";
  text: string;
  raw?: string;
  evidence?: Evidence[];
};
export type Job = {
  id: string;
  created: Date;
  progress: string;
  query?: string;
  started?: boolean;
  lease?: string;
  until?: Date;
};
export type Chat = {
  job?: Job;
  unreadAnswer?: string;
  failure?: { message: string; query?: string };
  owner: string;
  title: string;
  slot?: number;
  expires?: Date;
  updated: Date;
  files: Attachment[];
  messages: Message[];
  historyStart?: number;
  revision?: number;
  pendingRemoval?: string;
  indexed: boolean;
  removing?: boolean;
};
export const chats = () => connect().db.collection<Chat>("chats");
export const api = () => process.env.API_URL || "http://localhost:8000";
export class Problem extends Error {
  constructor(
    message: string,
    public status = 400,
  ) {
    super(message);
  }
}
// Older turns stored the model text without its per-answer reference map.
// A later retrieval can assign the same ID to a completely different page.
function displayMessage({ role, text, evidence }: Message) {
  if (role === "user") return { role, text };
  const legacy =
    /[【［\[(（〔]\s*DOC\s*#?\s*\d+(?:(?:\s*[,;，、&/]\s*|\s+)(?:DOC\s*)?\d+)*\s*[】］\])）〕]|(?<![\w/=#.-])DOC[ \t]*#?[ \t]*\d+(?!\w|\.\w)/gi;
  return { role, text: text.replace(legacy, "[Page unavailable]"), evidence };
}

export function publicChat(chat: Chat & { _id: ObjectId }) {
  return {
    id: chat._id,
    title: chat.title,
    guest: !!chat.expires,
    expires: chat.expires,
    files: chat.files,
    indexed: chat.indexed,
    unreadAnswer: chat.unreadAnswer,
    job: chat.job && {
      id: chat.job.id,
      progress: chat.job.progress,
      query: chat.job.query,
    },
    failure: chat.failure,
    messages: chat.messages.map(displayMessage),
  };
}
let indices: Promise<unknown> | undefined;
export async function indexes() {
  await (indices ??= Promise.all([
    chats().createIndex(
      { owner: 1, slot: 1 },
      { unique: true, partialFilterExpression: { slot: { $exists: true } } },
    ),
    chats().createIndex({ expires: 1 }),
    chats().createIndex({ "job.created": 1 }, { sparse: true }),
    connect()
      .db.collection("usage")
      .createIndex({ until: 1 }, { expireAfterSeconds: 0 }),
  ]).catch((e) => {
    indices = undefined;
    throw e;
  }));
}
export async function saveSlot(
  owner: string,
  save: (slot: number) => Promise<void>,
) {
  for (let slot = 0; slot < limits.saved; slot++) {
    try {
      await save(slot);
      return;
    } catch (e) {
      if (!(e instanceof MongoServerError && e.code === 11000)) throw e;
    }
  }
  throw new Problem(
    "Your saved chats are full. Delete a chat to free a slot.",
    409,
  );
}
export async function quota(key: string, limit: number, guest = false) {
  const usage = connect().db.collection<{
    _id: string;
    until: Date;
    count: number;
  }>("usage");
  const now = Date.now(),
    until = new Date(
      guest ? now + 3600000 : (Math.floor(now / 86400000) + 1) * 86400000,
    );
  const _id = key + (guest ? "" : until.toISOString());
  if (guest) await usage.deleteOne({ _id, until: { $lte: new Date() } });
  const item = await usage.findOneAndUpdate(
    { _id },
    { $inc: { count: 1 }, $set: { until } },
    { upsert: true, returnDocument: "after" },
  );
  if (item && item.count > limit)
    throw new Problem(
      guest
        ? "Guest limit reached. Sign in to continue or wait an hour."
        : "Daily limit reached. Try again after midnight UTC.",
      429,
    );
  return async () => {
    await usage.updateOne({ _id }, { $inc: { count: -1 } });
  };
}
export async function python(op: string, id: string, body: object = {}) {
  const payload = JSON.stringify(body);
  const claims = ["ask", "demo", "detach"].includes(op)
    ? { bodyHash: createHash("sha256").update(payload).digest("hex") }
    : {};
  const response = await fetch(api() + "/" + op, {
    method: "POST",
    redirect: "error",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + ticket(op, id, claims),
    },
    body: payload,
    signal: AbortSignal.timeout(265000),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data)
    throw new Problem(
      data?.detail === "Not Found"
        ? "Restart the Python backend to load the latest document service."
        : data?.detail ||
            "The document service is starting. Retry in a moment.",
      503,
    );
  return data;
}
export async function purge(id: ObjectId) {
  // Never send a purge command for a live chat.
  const marked = { _id: id, removing: true };
  if (!(await chats().findOne(marked, { projection: { _id: 1 } }))) return;
  const result = await python("remove", String(id));
  if (!result.removed) throw new Problem("Retry chat cleanup.", 503);
  const removed = await chats().deleteOne(marked);
  if (
    !removed.deletedCount &&
    (await chats().findOne(marked, { projection: { _id: 1 } }))
  )
    throw new Problem("Retry chat cleanup.", 503);
}

export async function finishRemoval(chat: Chat & { _id: ObjectId }) {
  if (!chat.pendingRemoval) return;
  const result = await python("detach", String(chat._id), {
    digest: chat.pendingRemoval,
    revision: chat.revision,
    files: chat.files,
  });
  if (!result.removed) throw new Problem("Retry file removal.", 503);
  await chats().updateOne(
    {
      _id: chat._id,
      revision: chat.revision,
      pendingRemoval: chat.pendingRemoval,
    },
    { $unset: { pendingRemoval: 1 } },
  );
}
