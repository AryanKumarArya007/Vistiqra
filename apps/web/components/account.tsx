"use client";
import { createAuthClient } from "better-auth/react";
import { useState, useRef, useEffect } from "react";
import { X } from "lucide-react";
import type { RecentChat } from "@/lib/client";
const auth = createAuthClient();
export type Session = {
  user: null | { name: string; email: string };
  emailReady: boolean;
  google: boolean;
  configured: boolean;
  recent: RecentChat[];
  connectionError?: string;
  connecting?: boolean;
};
export function Account({
  session,
  close,
  returnURL,
  reset,
}: {
  session: Session;
  close: () => void;
  returnURL: string;
  reset: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const [mode, set] = useState(
    reset ? "Reset password" : session.user ? "Profile" : "Sign in",
  );
  const [info, notice] = useState(""),
    [working, busy] = useState(false);
  const signup = mode === "Create account",
    profile = mode === "Profile",
    forgot = mode === "Forgot password",
    login = mode === "Sign in";
  function switchTo(value: string) {
    set(value);
    notice("");
  }
  async function run(task: () => Promise<any>, message?: string) {
    busy(true);
    notice("");
    try {
      const result = await task();
      if (result.error) notice(result.error.message || "Please try again.");
      else if (message) notice(message);
      else if (!result.data?.redirect) location.assign(returnURL);
    } catch {
      notice("Could not reach the account service.");
    } finally {
      busy(false);
    }
  }
  return (
    <dialog ref={dialog} onCancel={close} className="account">
      <button className="icon close" aria-label="Close" onClick={close}>
        <X size={18} />
      </button>
      <small>Vistiqra</small>
      <h2>{mode}</h2>
      {session.connecting && <p role="status">Connecting to your account…</p>}
      {session.connectionError && (
        <>
          <p role="alert">{session.connectionError}</p>
          <button className="outlineBtn" onClick={() => location.reload()}>
            Retry connection
          </button>
        </>
      )}
      {!session.connecting &&
        !session.connectionError &&
        !session.configured && (
          <p>
            Account setup is pending. Configure MongoDB and Better Auth to
            continue.
          </p>
        )}
      {session.google && (login || signup) && (
        <button
          className="outlineBtn"
          disabled={working}
          onClick={() =>
            run(() =>
              auth.signIn.social({
                provider: "google",
                callbackURL: returnURL,
              }),
            )
          }
        >
          Continue with Google
        </button>
      )}
      {(profile || session.emailReady) && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const fields = new FormData(e.currentTarget);
            const email = String(fields.get("email")),
              password = String(fields.get("password")),
              name = String(fields.get("name"));
            if (profile) return run(() => auth.updateUser({ name }));
            if (signup)
              return run(
                () =>
                  auth.signUp.email({
                    email,
                    password,
                    name,
                    callbackURL: returnURL,
                  }),
                "Check your inbox to verify your email.",
              );
            if (forgot)
              return run(
                () =>
                  auth.requestPasswordReset({
                    email,
                    redirectTo: location.origin + returnURL,
                  }),
                "If the account exists, a reset link is on its way.",
              );
            if (reset)
              return run(
                () =>
                  auth.resetPassword({ newPassword: password, token: reset }),
                "Password updated. Close this window and sign in.",
              );
            run(() =>
              auth.signIn.email({ email, password, callbackURL: returnURL }),
            );
          }}
        >
          {(signup || profile) && (
            <label>
              Name
              <input
                required
                name="name"
                maxLength={64}
                defaultValue={session.user?.name}
              />
            </label>
          )}
          {!reset && (
            <label>
              Email
              <input
                required
                name="email"
                type="email"
                defaultValue={session.user?.email}
                readOnly={profile}
              />
            </label>
          )}
          {!profile && !forgot && (
            <label>
              {reset ? "New password" : "Password"}
              <input
                name="password"
                required
                minLength={8}
                type="password"
                autoComplete={login ? "current-password" : "new-password"}
              />
            </label>
          )}
          {login && (
            <button type="button" onClick={() => switchTo("Forgot password")}>
              Forgot password?
            </button>
          )}
          <button disabled={working} className="pill">
            {profile ? "Save changes" : forgot ? "Send reset link" : mode}
          </button>
        </form>
      )}
      {!profile && !reset && session.emailReady && (
        <button onClick={() => switchTo(login ? "Create account" : "Sign in")}>
          {login ? "Create an account" : "Back to sign in"}
        </button>
      )}
      {profile && (
        <button
          onClick={async () => {
            await auth.signOut();
            sessionStorage.clear();
            location.assign("/chat");
          }}
        >
          Sign out
        </button>
      )}
      {!profile &&
        !session.emailReady &&
        session.configured &&
        !session.google && <p>Sign-in providers are not configured yet.</p>}
      {info && <p role="status">{info}</p>}
    </dialog>
  );
}
