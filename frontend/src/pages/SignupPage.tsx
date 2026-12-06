import { useState } from "react";
import type { FormEvent } from "react";

import { useAuth } from "../auth";
import { ResendConfirmation } from "../components/ResendConfirmation";
import { Link } from "../router";

const PERKS = [
  "Search films and TV shows, or add a whole shelf from one photo",
  "See every disc on a shelf, with the story and cast a click away",
  "Track DVD, Blu-ray and 4K copies, and where you keep them",
  "Your numbers: discs, films, shows and hours of film",
];

/** Create an account: its own page, wider than log in, with what you get on the left. */
export function SignupPage() {
  const { register } = useAuth();
  // Arriving from "No account found" on the log-in page brings the email along.
  const [email, setEmail] = useState(
    () => new URLSearchParams(window.location.search).get("email") ?? "",
  );
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Set once the account is created: show "check your inbox" instead of the form.
  const [sentTo, setSentTo] = useState<string | null>(null);

  const mismatch = confirm.length > 0 && confirm !== password;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    // The "don't match" hint under the second box already says what's wrong.
    if (password !== confirm) return;
    setBusy(true);
    try {
      // Creates the account; a link to confirm the email is on its way.
      await register(email, password);
      setSentTo(email.trim().toLowerCase());
      setBusy(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Something went wrong. Try again.";
      setError(
        message === "Email already registered"
          ? "There's already an account with that email. Log in instead?"
          : message,
      );
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <div className="signup-card">
        <section className="signup-pitch" aria-label="What you get">
          <h2>Start your shelf</h2>
          <p>A free NeverDisc account keeps your whole disc collection in one place.</p>
          <ul>
            {PERKS.map((perk) => (
              <li key={perk}>{perk}</li>
            ))}
          </ul>
        </section>

        <div className="signup-form">
          {sentTo ? (
            <>
              <h1>Check your inbox</h1>
              <div className="auth-notice sent-notice" role="status">
                <p>
                  We&apos;ve sent a link to <strong>{sentTo}</strong>. Click it to confirm your
                  email and you&apos;ll be logged straight in.
                </p>
              </div>
              <ResendConfirmation email={sentTo} />
              <p className="auth-switch">
                Wrong email?{" "}
                <button type="button" className="text-button" onClick={() => setSentTo(null)}>
                  Start again
                </button>
              </p>
            </>
          ) : (
          <>
          <h1>Create your account</h1>
          <p className="muted">Free, and it takes a few seconds.</p>

          <form onSubmit={handleSubmit}>
            <label>
              Email
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                autoFocus
                required
              />
            </label>
            <label>
              Choose a password
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                minLength={8}
                required
              />
            </label>
            <p className="muted hint">At least 8 characters.</p>
            <label>
              Type it again
              <input
                type="password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                autoComplete="new-password"
                minLength={8}
                required
                aria-invalid={mismatch}
              />
            </label>
            {mismatch && <p className="error hint">The passwords don't match yet.</p>}
            {error && <p className="error">{error}</p>}
            <button type="submit" className="button primary" disabled={busy}>
              {busy ? "Creating your account…" : "Create my account"}
            </button>
          </form>

          <p className="muted small-note signup-privacy">
            By creating an account you agree to the <Link to="/privacy">privacy policy</Link>.
          </p>
          <p className="auth-switch">
            Already have an account? <Link to="/login">Log in</Link>
          </p>
          </>
          )}
        </div>
      </div>
      <Link to="/" className="text-button back-link">
        ← Back to the home page
      </Link>
    </main>
  );
}
