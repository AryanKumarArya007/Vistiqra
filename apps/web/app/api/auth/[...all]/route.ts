import { configured, connect } from "@/lib/auth";
async function handler(request: Request) {
  if (!configured())
    return Response.json(
      { message: "Configure MongoDB and Better Auth first." },
      { status: 503 },
    );
  return connect().auth.handler(request);
}
export { handler as GET, handler as POST };
