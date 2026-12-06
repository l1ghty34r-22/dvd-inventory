import { useState } from "react";
import type { ReactNode } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { navigate } from "../router";

/**
 * "Try the demo": makes a fresh demo account with a sample shelf and logs straight in.
 * Each click gets its own account, so visitors never see each other's changes.
 */
export function DemoButton({
  className,
  children = "Try the demo",
}: {
  className: string;
  children?: ReactNode;
}) {
  const { loginWithToken } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { access_token } = await api.startDemo();
      await loginWithToken(access_token);
      navigate("/dashboard/collection");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't open the demo. Try again.");
      setBusy(false);
    }
  }

  return (
    <span className="demo-start">
      <button type="button" className={className} onClick={start} disabled={busy}>
        {busy ? "Setting up the demo…" : children}
      </button>
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
    </span>
  );
}

/** Shown to demo accounts: what this is, and the way to a real account. */
export function DemoBanner() {
  const { user, logout } = useAuth();
  if (!user?.is_demo) return null;

  function signUp() {
    logout();
    navigate("/signup");
  }

  return (
    <div className="demo-banner" role="status">
      <p>
        <strong>You&apos;re trying the demo.</strong> This sample shelf is yours to change, and
        it&apos;s deleted after 24 hours.
      </p>
      <button type="button" className="button secondary" onClick={signUp}>
        Create my own account
      </button>
    </div>
  );
}
