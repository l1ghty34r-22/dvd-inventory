"""Get a Gmail refresh token so NeverDisc can send email as your Gmail account.

Run it once on your own computer (not on the server):

    cd backend
    .venv\\Scripts\\python scripts\\gmail_token.py        (Windows)
    .venv/bin/python scripts/gmail_token.py              (macOS / Linux)

It asks for the Client ID and Client secret of a "Desktop app" OAuth client from Google Cloud,
opens Google in your browser to approve "Send email on your behalf", and prints the three values
to put on the server: GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET and GMAIL_REFRESH_TOKEN.
Then it can send you a test email to prove it works.

Nothing is saved to disk. The token can only send email (scope gmail.send): it can't read,
delete or change anything in your mailbox. Revoke it any time at
https://myaccount.google.com/permissions
"""

import base64
import getpass
import hashlib
import http.server
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from email.message import EmailMessage

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
SCOPE = "https://www.googleapis.com/auth/gmail.send"


def wait_for_code(
    state: str,
) -> tuple[dict[str, str], http.server.HTTPServer, threading.Thread]:
    """Start listening on a random local port for Google's redirect (one request).

    Returns the dict that gets "redirect_uri" now and "code" (or "error") once Google calls back,
    the server, and the thread to join."""
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - name set by http.server
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if query.get("state", [""])[0] != state:
                self.send_error(400, "State did not match; start again.")
                return
            if "error" in query:
                result["error"] = query["error"][0]
                message = "Access was not granted. You can close this tab."
            else:
                result["code"] = query.get("code", [""])[0]
                message = "Done! You can close this tab and go back to the terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"<p style='font:16px sans-serif'>{message}</p>".encode())

        def log_message(self, *args):  # keep the terminal quiet
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect_uri = f"http://127.0.0.1:{server.server_port}/"
    result["redirect_uri"] = redirect_uri
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    return result, server, thread


def main() -> None:
    print(__doc__.split("\n\n")[0] + "\n")
    client_id = input("Client ID: ").strip()
    client_secret = getpass.getpass("Client secret (hidden as you type or paste): ").strip()
    if not client_id or not client_secret:
        sys.exit("Both the Client ID and the Client secret are needed.")

    state = secrets.token_urlsafe(16)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    result, server, thread = wait_for_code(state)
    url = (
        AUTH_URL
        + "?"
        + urllib.parse.urlencode(
            {
                "client_id": client_id,
                "redirect_uri": result["redirect_uri"],
                "response_type": "code",
                "scope": SCOPE,
                # offline + consent: Google hands out a refresh token, not just an hour-long one.
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
    )
    print("\nOpening Google in your browser. If it doesn't open, copy this link into it:\n")
    print(url + "\n")
    print('If Google says "Google hasn\'t verified this app": click Advanced, then')
    print('"Go to NeverDisc (unsafe)". It is your own app, so that is expected.\n')
    webbrowser.open(url)
    thread.join(timeout=600)
    server.server_close()

    if "error" in result:
        sys.exit(f"Google said: {result['error']}. Nothing was changed.")
    if not result.get("code"):
        sys.exit("No answer from Google within 10 minutes. Run the script again.")

    response = httpx.post(
        TOKEN_URL,
        data={
            "code": result["code"],
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": result["redirect_uri"],
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
        timeout=20,
    )
    if response.is_error:
        sys.exit(f"Google refused: {response.status_code} {response.text}")
    tokens = response.json()
    refresh = tokens.get("refresh_token")
    if not refresh:
        sys.exit(
            "Google didn't return a refresh token. Remove NeverDisc at "
            "https://myaccount.google.com/permissions and run this again."
        )

    print("Success. Put these three on the server (Render -> Environment):\n")
    print(f"GMAIL_CLIENT_ID={client_id}")
    print(f"GMAIL_CLIENT_SECRET={client_secret}")
    print(f"GMAIL_REFRESH_TOKEN={refresh}\n")
    print("Keep them secret: together they let anyone send email as you.\n")

    to = input("Send a test email to (your Gmail address, or Enter to skip): ").strip()
    if to:
        message = EmailMessage()
        message["To"] = to
        message["Subject"] = "NeverDisc test email"
        message.set_content("It works: NeverDisc can send email through your Gmail.")
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        sent = httpx.post(
            SEND_URL,
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
            json={"raw": raw},
            timeout=20,
        )
        print(
            "Test email sent. Check your inbox." if sent.is_success else f"Test failed: {sent.text}"
        )


if __name__ == "__main__":
    main()
