import { randomUUID } from "node:crypto";
import { verify } from "@/lib/tickets";
import { questionHistory } from "@/lib/chat-files";
import { chats, python, limits, quota, Problem } from "@/lib/chats";

export const maxDuration = 300;

// Only the document service can drive this route. One call advances one job.
// A short polling request or a single generation fits the web request budget.
export async function POST(request: Request) {
  try {
    const token = request.headers
      .get("authorization")
      ?.match(/^Bearer (.+)$/)?.[1];
    if (!token || !verify(token, "dispatch", "0".repeat(24))) throw Error();
  } catch {
    return new Response(null, { status: 401 });
  }
  const collection = chats();
  const lease = randomUUID();
  const now = new Date();
  const live = () => ({
    removing: { $ne: true },
    $or: [{ expires: { $exists: false } }, { expires: { $gt: new Date() } }],
  });
  const eligible = {
    ...live(),
    "job.created": { $exists: true },
    pendingRemoval: { $exists: false },
  };
  const chat = await collection.findOneAndUpdate(
    { ...eligible, "job.until": { $lte: now } },
    {
      $set: {
        "job.started": true,
        "job.lease": lease,
        "job.until": new Date(+now + 295000),
      },
    },
    // Finish the job already occupying the single model worker before
    // starting an older upload that was waiting for its last attachment.
    { sort: { "job.started": -1, "job.created": 1 }, returnDocument: "after" },
  );
  if (!chat?.job) {
    return Response.json({
      active: !!(await collection.findOne(eligible, {
        projection: { _id: 1 },
      })),
    });
  }
  const job = chat.job;
  const guard = () => ({
    ...live(),
    _id: chat._id,
    "job.id": job.id,
    "job.lease": lease,
  });
  const id = String(chat._id);
  let immediate = false;
  const release = async (progress: string, indexed = chat.indexed) => {
    await collection.updateOne(guard(), {
      $set: { indexed, "job.progress": progress, "job.until": new Date() },
      $unset: { "job.lease": 1 },
    });
  };
  const args = {
    files: chat.files,
    revision: chat.revision ?? 0,
    indexed: chat.indexed,
  };
  const refunds: Array<() => Promise<void>> = [];
  try {
    if (!job.query || job.progress !== "Answering") {
      const result = await python("ask", id, {
        ...args,
        prepare_only: true,
        release_when_ready: !job.query,
      });
      if (result.pending) await release(result.progress || "Reading documents");
      else if (!result.ready) throw Error();
      else if (job.query) {
        await release("Answering", true);
        immediate = true;
      } else
        await collection.updateOne(guard(), {
          $set: { indexed: true },
          $unset: { job: 1 },
        });
    } else {
      const guest = !!chat.expires;
      refunds.push(
        await quota(chat.owner, guest ? limits.guest : limits.user, guest),
      );
      refunds.push(await quota("questions", limits.daily));
      const result = await python("ask", id, {
        ...args,
        query: job.query,
        history: questionHistory(chat),
      });
      if (result.pending) {
        await release(result.progress || "Reading documents");
      } else {
        if (typeof result.text !== "string" || !result.text.trim())
          throw Error();
        // Commit the pair and clear the job together. Cancellation, a new
        // file set, expiry or deletion invalidates the guard.
        const saved = await collection.updateOne(guard(), {
          $push: {
            messages: {
              $each: [
                { role: "user", text: job.query },
                {
                  role: "assistant",
                  text: result.text,
                  raw: result.raw,
                  evidence: result.evidence ?? [],
                },
              ],
            },
          },
          $set: { indexed: true, updated: new Date(), unreadAnswer: job.id },
          $unset: { job: 1 },
        });
        if (saved.modifiedCount) refunds.length = 0;
      }
    }
  } catch (e) {
    const message =
      e instanceof Problem ? e.message : "Processing failed. Please retry.";
    if (message.includes("document worker is busy"))
      await release("Waiting for the document worker");
    else
      await collection.updateOne(guard(), {
        $set: { failure: { message, query: job.query } },
        $unset: { job: 1 },
      });
  } finally {
    await Promise.allSettled(refunds.map((refund) => refund()));
  }
  return Response.json({ active: true, immediate });
}
