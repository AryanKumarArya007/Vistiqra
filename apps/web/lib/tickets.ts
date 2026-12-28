import { createHmac, timingSafeEqual } from "node:crypto";
function signature(value: string) {
  const key = process.env.SERVICE_SECRET;
  if (!key || key.length < 32)
    throw Error("Set SERVICE_SECRET in both services.");
  return createHmac("sha256", key).update(value).digest("base64url");
}
const encode = (data: object) =>
  Buffer.from(JSON.stringify(data)).toString("base64url");
export function ticket(op: string, chat: string, fields: object = {}) {
  const value =
    encode({ alg: "HS256", typ: "JWT" }) +
    "." +
    encode({ op, chat, ...fields, exp: Math.floor(Date.now() / 1000) + 300 });
  return value + "." + signature(value);
}
export function verify(value: string, op: string, chat: string) {
  const [header, payload, sig, ...rest] = value.split(".");
  const expected = signature(header + "." + payload);
  if (
    rest.length ||
    !sig ||
    Buffer.byteLength(sig) !== expected.length ||
    !timingSafeEqual(Buffer.from(sig), Buffer.from(expected))
  )
    return;
  const claims = JSON.parse(Buffer.from(payload, "base64url").toString());
  if (
    claims.op === op &&
    claims.chat === chat &&
    claims.exp * 1000 > Date.now()
  )
    return claims;
}
