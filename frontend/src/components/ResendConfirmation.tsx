import { useState } from "react";

import { api } from "../api";

/** "Didn't get it? Resend the email" for an address waiting to be confirmed. */
export function ResendConfirmation({ email }: { email: string }) {
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [message, setMessage] = useState<string | null>(null);

  async function resend() {
    setState("sending");
    try {
      setMessage((await api.resendVerification(email)).message);
      setState("sent");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not send it. Try again.");
      setState("error");
    }
  }

  return (
    <div className="resend">
      {state === "sent" ? (
        <p className="confirm">{message}</p>
      ) : (
        <button
          type="button"
          className="button secondary"
          onClick={() => void resend()}
          disabled={state === "sending"}
        >
          {state === "sending" ? "Sending…" : "Resend the email"}
        </button>
      )}
      {state === "error" && <p className="error">{message}</p>}
      <p className="muted small-note">Not there? Check spam. You can resend once a minute.</p>
    </div>
  );
}
