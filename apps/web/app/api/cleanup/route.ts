import { chats, purge, finishRemoval } from "@/lib/chats";
export const maxDuration = 300;
export async function GET(req: Request) {
  if (
    !process.env.CRON_SECRET ||
    req.headers.get("authorization") !== "Bearer " + process.env.CRON_SECRET
  )
    return new Response(null, { status: 401 });
  const expired = { expires: { $lte: new Date() } };
  await chats().updateMany(expired, { $set: { removing: true } });
  const rows = await chats()
    .find({ removing: true }, { projection: { _id: 1 } })
    .limit(100)
    .toArray();
  let removed = 0;
  for (const row of rows) {
    try {
      await purge(row._id);
      removed++;
    } catch {}
  }
  const retries = await chats()
    .find({ pendingRemoval: { $exists: true }, removing: { $ne: true } })
    .limit(100)
    .toArray();
  let failedFiles = 0;
  for (const chat of retries) {
    try {
      await finishRemoval(chat);
    } catch {
      failedFiles++;
    }
  }
  return Response.json({
    removed,
    pending: rows.length - removed,
    failedFiles,
  });
}
