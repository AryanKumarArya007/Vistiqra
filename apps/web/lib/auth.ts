import { betterAuth } from "better-auth";
import { mongodbAdapter } from "@better-auth/mongo-adapter";
import { MongoClient } from "mongodb";

const env = process.env;
export const configured = () =>
  Boolean(env.MONGODB_URI && env.BETTER_AUTH_SECRET && env.BETTER_AUTH_URL);
export const google = Boolean(env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET);
export const emailReady = Boolean(env.EMAIL_FROM && env.BREVO_API_KEY);
async function mail(to: string, url: string, subject: string) {
  if (!emailReady) throw Error("Email delivery is not configured");
  const result = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: {
      "api-key": env.BREVO_API_KEY!,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      sender: { name: "Vistiqra", email: env.EMAIL_FROM },
      to: [{ email: to }],
      subject,
      textContent:
        subject +
        "\n\n" +
        url +
        "\n\nIf you did not request this, ignore this email.",
    }),
  });
  if (!result.ok) throw Error("Email could not be sent");
}
function setup() {
  const client = new MongoClient(env.MONGODB_URI!, {
    serverSelectionTimeoutMS: 7000,
    maxPoolSize: 8,
  });
  const db = client.db();
  const auth = betterAuth({
    database: mongodbAdapter(db, { client, transaction: false }),
    secret: env.BETTER_AUTH_SECRET,
    baseURL: env.BETTER_AUTH_URL,
    emailAndPassword: {
      enabled: emailReady,
      requireEmailVerification: true,
      revokeSessionsOnPasswordReset: true,
      sendResetPassword: async ({ user, url }) =>
        mail(user.email, url, "Reset your Vistiqra password"),
    },
    emailVerification: {
      sendOnSignUp: true,
      autoSignInAfterVerification: true,
      sendVerificationEmail: async ({ user, url }) =>
        mail(user.email, url, "Verify your Vistiqra email"),
    },
    socialProviders: google
      ? {
          google: {
            clientId: env.GOOGLE_CLIENT_ID!,
            clientSecret: env.GOOGLE_CLIENT_SECRET!,
          },
        }
      : {},
    rateLimit: { enabled: true, storage: "database" },
  });
  return { auth, db };
}
let services: ReturnType<typeof setup> | undefined;
export function connect() {
  return (services ??= setup());
}
