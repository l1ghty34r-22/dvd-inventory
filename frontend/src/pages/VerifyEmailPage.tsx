import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { ResendConfirmation } from "../components/ResendConfirmation";
import { Link, navigate } from "../router";

/** Opened from the "confirm your email" link: confirms it and logs you in. */
export function VerifyEmailPage() {
  const { loginWithToken } = useAuth();
  const [token] = useState(() => new URLSearchParams(window.location.search).get("token") ?? "");
  const [state, setState] = useState<"working" | "done" | "error">(token ? "working" : "error");
  const [error, setError] = useState<string | null>(
    token ? null : "This page needs the link from your confirmation email.",
  );
  const [email, setEmail] = useState("");
  const [resendFor, setResendFor] = useState<string | null>(null);
  // The link works once; don't let React's double-run in development spend it twice.
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    void (async () => {
      try {
        const { access_token } = await api.verifyEmail(token);
        await loginWithToken(access_token);
        setState("done");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
        setState("error");
      }
    })();
  }, [token, loginWithToken]);

  function askAgain(event: FormEvent) {
    event.preventDefault();
    setResendFor(email.trim());
  }

  return (
    <main className="auth">
      <div className="auth-card login-card">
        {state === "working" && (
          <>
            <h1>Confirming…</h1>
            <p className="muted">One moment.</p>
          </>
        )}
        {state === "done" && (
          <>
            <h1>Email confirmed</h1>
            <div className="auth-notice sent-notice" role="status">
              <p>
                <strong>You&apos;re all set.</strong> Your email is confirmed and you&apos;re
                logged in.
              </p>
            </div>
            <button
              type="button"
              className="button primary auth-wide-button"
              onClick={() => navigate("/dashboard/collection")}
            >
              Go to my collection
            </button>
          </>
        )}
        {state === "error" && (
          <>
            <h1>Link not working</h1>
            <div className="auth-notice" role="alert">
              <p>{error}</p>
            </div>
            {resendFor ? (
              <ResendConfirmation email={resendFor} />
            ) : (
              <form onSubmit={askAgain}>
                <label>
                  Your email, to send a new link
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoComplete="email"
                    required
                  />
                </label>
                <button type="submit" className="button primary">
                  Continue
                </button>
              </form>
            )}
            <p className="auth-switch">
              Already confirmed? <Link to="/login">Log in</Link>
            </p>
          </>
        )}
      </div>
    </main>
  );
}
