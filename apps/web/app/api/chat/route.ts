import { readAction } from "@/lib/request-guard";
import { after } from "next/server";
import { cookies } from "next/headers";
import { ObjectId } from "mongodb";
import { createHash, randomBytes } from "node:crypto";
import { configured, connect, emailReady, google } from "@/lib/auth";
import { ticket, verify } from "@/lib/tickets";
import { withoutFile } from "@/lib/chat-files";
import {
  api,
  limits,
  indexes,
  chats,
  publicChat,
  finishRemoval,
  Problem,
  purge,
  python,
  quota,
  saveSlot,
  type Chat,
  type Job,
  type Attachment,
} from "@/lib/chats";

export const maxDuration = 300;
const json = (value: unknown, init?: ResponseInit) =>
  Response.json(value, {
    ...init,
    headers: { "Cache-Control": "private, no-store" },
  });
export async function POST(request: Request) {
  try {
    const body = await readAction(request);
    if (body instanceof Response) return body;
    const {
      op,
      id,
      name,
      query,
      jobId,
      digest,
      digests,
      receipt,
      size,
      page,
      original,
    } = body;
    if (typeof op !== "string") throw new Problem("Invalid action.");
    const config = { google, emailReady, configured: configured() };
    if (!configured()) {
      if (op === "init") return json({ ...config, user: null, recent: [] });
      throw new Problem(
        "Add MongoDB and Better Auth settings in apps/web/.env to start chatting.",
        503,
      );
    }
    const jar = await cookies();
    let token = jar.get("vistiqra-guest")?.value;
    if (!token || !/^[a-f0-9]{64}$/.test(token)) {
      token = randomBytes(32).toString("hex");
      jar.set("vistiqra-guest", token, {
        httpOnly: true,
        sameSite: "lax",
        secure: process.env.BETTER_AUTH_URL?.startsWith("https"),
        path: "/",
        maxAge: 86400,
      });
    }
    const guest = "guest:" + createHash("sha256").update(token).digest("hex");
    const session = await connect().auth.api.getSession({
      headers: request.headers,
    });
    const user = session?.user,
      owner = user ? "user:" + user.id : guest;
    const now = new Date(),
      expires = new Date(+now + 3600000);
    await indexes();
    const collection = chats();
    if (op === "init" || op === "recent") {
      // Local installs may have no cleanup cron. Retry only this visitor's purges.
      if (op === "init")
        after(async () => {
          try {
            const pending = await collection
              .find(
                { owner: { $in: [owner, guest] }, removing: true },
                { projection: { _id: 1 } },
              )
              .limit(10)
              .toArray();
            for (const row of pending) {
              try {
                await purge(row._id);
              } catch {
                /* Still marked for retry. */
              }
            }
          } catch {
            /* The next visit or scheduled cleanup can retry. */
          }
        });
      const recent = user
        ? await collection
            .find(
              { owner, removing: { $ne: true } },
              { projection: { title: 1, "job.id": 1, unreadAnswer: 1 } },
            )
            .sort({ updated: -1 })
            .toArray()
        : [];
      const rows = recent.map((c) => ({
        id: c._id,
        title: c.title,
        processing: !!c.job,
        unreadAnswer: c.unreadAnswer,
      }));
      if (op === "recent") return json(rows);
      return json({
        ...config,
        user: user ? { name: user.name, email: user.email } : null,
        recent: rows,
      });
    }
    if (op === "new") {
      await quota("create:" + owner, 50);
      const chat: Chat & { _id: ObjectId } = {
        _id: new ObjectId(),
        owner,
        title: "New chat",
        updated: now,
        files: [],
        messages: [],
        indexed: false,
      };
      if (user)
        await saveSlot(owner, async (slot) => {
          await collection.insertOne({ ...chat, slot });
        });
      else {
        chat.expires = expires;
        await collection.insertOne(chat);
      }
      return json(publicChat(chat));
    }
    if (typeof id !== "string" || !ObjectId.isValid(id))
      throw new Problem("Invalid chat.");
    const _id = new ObjectId(id);
    const access = {
      _id,
      owner: { $in: [owner, guest] },
      removing: { $ne: true },
      $or: [{ expires: { $exists: false } }, { expires: { $gt: now } }],
    };
    if (op === "seen") {
      // An acknowledgement for an older answer must never clear a newer one.
      if (typeof jobId !== "string" || !/^[a-f0-9]{32}$/.test(jobId))
        throw new Problem("Invalid answer identifier.");
      await collection.updateOne(
        { ...access, unreadAnswer: jobId },
        { $unset: { unreadAnswer: 1 } },
      );
      return json({ ok: true });
    }
    // Keep progress polls small even when a chat has a long transcript.
    if (op === "status" && typeof jobId === "string") {
      const pending = await collection.findOne(
        { ...access, "job.id": jobId },
        { projection: { "job.progress": 1 } },
      );
      if (pending?.job) return json({ progress: pending.job.progress });
    }
    const chat = await collection.findOne(access);
    if (!chat) throw new Problem("Chat unavailable or expired.", 404);
    // Reading a chat or a retained attachment never depends on the cleanup worker.
    if (chat.job?.query && ["upload", "attach", "detach", "ask"].includes(op))
      throw new Problem("A question is already queued in this chat.", 409);
    if (
      chat.pendingRemoval &&
      !["delete", "open", "preview", "status"].includes(op)
    ) {
      await finishRemoval(chat);
      if (op === "detach" && digest === chat.pendingRemoval)
        return json(publicChat(chat));
    }
    const temporary = chat.owner === guest;
    const activity = { updated: now, ...(temporary ? { expires } : {}) };
    function schedule(text?: string): Job {
      return {
        id: randomBytes(16).toString("hex"),
        created: chat?.job?.created ?? now,
        started: !!chat?.job?.started,
        until: new Date(+now + (text ? 0 : 750)),
        progress:
          text && chat?.indexed && !chat.job
            ? "Answering"
            : chat?.job && text
              ? chat.job.progress
              : "Reading documents",
        ...(text ? { query: text } : {}),
      };
    }
    function notifyWorker() {
      after(async () => {
        try {
          await python("wake", String(_id));
        } catch {
          /* The dispatcher also checks MongoDB on startup and idle timeout. */
        }
      });
    }
    const update = async (fields: Partial<Chat>) => {
      const changesWork = [
        "attach",
        "detach",
        "ask",
        "cancel",
        "retry",
      ].includes(op);
      const unset = changesWork
        ? { failure: 1 as const, ...(!fields.job ? { job: 1 as const } : {}) }
        : {};
      const result = await collection.findOneAndUpdate(
        {
          ...access,
          owner: chat.owner,
          ...(op === "cancel"
            ? { "job.id": jobId, "job.progress": { $ne: "Answering" } }
            : changesWork
              ? { "job.query": { $exists: false } }
              : {}),
          updated: chat.updated,
          revision: chat.revision ?? { $exists: false },
        },
        {
          $set: { ...activity, ...fields },
          ...(changesWork ? { $unset: unset } : {}),
        },
        { returnDocument: "after" },
      );
      if (!result) throw new Problem("Chat changed. Reload to continue.", 409);
      if (fields.job) notifyWorker();
      if (op === "detach") {
        try {
          await finishRemoval(result);
        } catch {
          // Mongo has committed the change. The cleanup job retries this revision.
          return json({ ...publicChat(result), cleanupPending: true });
        }
      }
      return json(publicChat(result));
    };
    switch (op) {
      case "preview": {
        const file = chat.files.find((f) => f.digest === digest);
        if (!file) throw new Problem("Attachment no longer available.", 404);
        if (
          typeof page !== "number" ||
          !Number.isSafeInteger(page) ||
          page < 1 ||
          (page > file.pages && !/\.csv$/i.test(file.name))
        )
          throw new Problem("Invalid page.");
        const token = ticket("preview", id, {
          digest: file.digest,
          name: file.name,
          page,
          original: original === true,
          layout: true,
          revision: chat.revision ?? 0,
        });
        const response = await fetch(api() + "/preview", {
          method: "POST",
          cache: "no-store",
          redirect: "error",
          signal: request.signal,
          headers: { Authorization: "Bearer " + token },
        });
        if (!response.ok) {
          const detail = (await response.json().catch(() => null))?.detail;
          throw new Problem(
            detail === "Not Found"
              ? "The document service needs an update. Restart the Python backend to preview files."
              : response.status === 404
                ? "This attachment or page is no longer available in storage."
                : "Unable to display this file. Try downloading the original.",
            response.status,
          );
        }
        return new Response(response.body, {
          headers: {
            "Content-Type":
              response.headers.get("content-type") ||
              "application/octet-stream",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            ...(original === true
              ? { "Content-Disposition": "attachment" }
              : {}),
          },
        });
      }
      case "status":
        return json(publicChat(chat));
      case "open":
        if (chat.job) notifyWorker();
        if (!temporary) return json(publicChat(chat));
        // Opening a guest chat during a refresh must not invalidate a
        // simultaneous submission's optimistic concurrency check.
        const opened = await collection.findOneAndUpdate(
          { ...access, owner: guest },
          { $max: { expires } },
          { returnDocument: "after" },
        );
        if (!opened) throw new Problem("Chat unavailable or expired.", 404);
        return json(publicChat(opened));
      case "cancel":
        if (
          typeof jobId !== "string" ||
          !chat.job?.query ||
          chat.job.id !== jobId
        )
          throw new Problem("The question is no longer queued.", 409);
        return update(chat.indexed ? {} : { job: schedule() });
      case "retry":
        if (!chat.files.length || !chat.failure)
          throw new Problem("No failed task to retry.");
        return update({ job: schedule(chat.failure.query) });
      case "delete": {
        const removed = await collection.updateOne(
          { ...access, owner: chat.owner },
          {
            // Redact the transcript immediately even when the storage service is down.
            $set: {
              removing: true,
              messages: [],
              files: [],
              title: "",
              indexed: false,
            },
            $unset: {
              slot: 1,
              pendingRemoval: 1,
              historyStart: 1,
              job: 1,
              failure: 1,
              unreadAnswer: 1,
            },
          },
        );
        if (!removed.modifiedCount)
          throw new Problem("Chat changed. Reload to continue.", 409);
        try {
          await purge(_id);
        } catch {
          // The chat is already hidden and marked for the scheduled purge.
          return json({ ok: true, cleanupPending: true });
        }
        return json({ ok: true });
      }
      case "save": {
        if (!user) throw new Problem("Sign in first.", 401);
        if (!temporary) return json(publicChat(chat));
        await saveSlot(owner, async (slot) => {
          const r = await collection.updateOne(
            { ...access, owner: guest },
            { $set: { owner, slot, updated: now }, $unset: { expires: 1 } },
          );
          if (!r.modifiedCount)
            throw new Problem("Chat already saved or expired.", 409);
        });
        return json(publicChat({ ...chat, owner, expires: undefined }));
      }
      case "rename":
        if (typeof name === "string" && name.trim())
          return update({ title: name.trim().slice(0, 80) });
        break;
      case "detach": {
        if (typeof digest !== "string" || !/^[a-f0-9]{64}$/.test(digest))
          throw new Problem("Invalid attachment.");
        const changes = withoutFile(chat, name, digest);
        if (!changes)
          throw new Problem("File no longer attached. Reload this chat.", 409);
        return update({
          ...changes,
          ...(changes.files.length ? { job: schedule() } : {}),
          revision: (chat.revision ?? 0) + 1,
          pendingRemoval: digest,
        });
      }
      case "upload":
      case "attach": {
        const claim =
          op === "attach" ? verify(String(receipt), "receipt", id) : undefined;
        const file = claim?.file as Attachment | undefined;
        if (file && (claim.revision ?? 0) !== (chat.revision ?? 0))
          throw new Problem("Files changed. Upload again.", 409);
        const filename = file?.name ?? name,
          hash = file?.digest ?? digest;
        if (op === "attach" && !file) throw new Problem("Upload expired.");
        if (
          typeof filename !== "string" ||
          !filename.trim() ||
          Buffer.byteLength(filename) > 1024 ||
          /[\\/\u0000-\u001f\u007f]/.test(filename) ||
          typeof hash !== "string" ||
          !/^[a-f0-9]{64}$/.test(hash)
        )
          throw new Problem("Invalid file.");
        if (
          chat.files.some(
            (f) =>
              f.digest === hash ||
              f.name.toLowerCase() === filename.toLowerCase(),
          )
        )
          throw new Problem("File or filename already in this chat.");
        if (file)
          return update({
            job: schedule(),
            files: [
              ...chat.files,
              { ...file, fromMessage: chat.messages.length },
            ],
            indexed: false,
            title: chat.title === "New chat" ? filename : chat.title,
          });
        if (
          typeof size !== "number" ||
          !Number.isSafeInteger(size) ||
          size <= 0
        )
          throw new Problem("Select a non-empty file.");
        if (size > Number(process.env.MAX_UPLOAD_BYTES || 104857600))
          throw new Problem("File exceeds the server upload limit.", 413);
        await quota("uploads", limits.uploads);
        return json({
          url: api() + "/upload",
          token: ticket("upload", id, {
            name: filename,
            digest: hash,
            bytes: size,
            revision: chat.revision ?? 0,
          }),
        });
      }
      case "ask": {
        if (
          digests !== undefined &&
          (!Array.isArray(digests) ||
            digests.length !== chat.files.length ||
            chat.files.some((f, i) => f.digest !== digests[i]))
        )
          throw new Problem(
            "Files changed while your question was waiting. Reopen this chat and review the files before sending.",
            409,
          );
        if (
          typeof query !== "string" ||
          !query.trim() ||
          query.length > 3000 ||
          !chat.files.length
        )
          throw new Problem("Attach a document and enter a question.");
        return update({ job: schedule(query.trim()) });
      }
    }
    throw new Problem("Invalid action.");
  } catch (e) {
    return json(
      {
        error:
          e instanceof Problem
            ? e.message
            : e instanceof Error && e.name.startsWith("Mongo")
              ? "Vistiqra cannot reach MongoDB. Check the database connection and try again."
              : "Service unavailable. Check the server settings and retry.",
      },
      { status: e instanceof Problem ? e.status : 503 },
    );
  }
}
