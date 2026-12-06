"""The emails NeverDisc sends, as (subject, plain text, HTML).

Email apps are much stricter than browsers: layout uses tables and inline styles, there is no
CSS file or web font, and images must be PNG/JPEG at a public address (Gmail doesn't show SVG).
The plain-text part is for apps that don't show HTML.
"""

from html import escape

ACCENT = "#d6286f"  # the site's neon pink, a shade deeper so white text reads on it
INK = "#16171d"
MUTED = "#5d6070"
LINE = "#e3e5ea"
PAGE = "#f4f5f8"
FONT = "-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def _layout(site: str, preheader: str, body: str) -> str:
    """The shared frame: logo and name on top, a white card, and a small footer."""
    site = escape(site, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>NeverDisc</title>
</head>
<body style="margin:0;padding:0;background:{PAGE};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
  style="background:{PAGE};">
  <tr><td align="center" style="padding:32px 16px;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
      style="max-width:520px;">
      <tr><td style="padding:0 4px 20px;">
        <a href="{site}" style="text-decoration:none;color:{INK};">
          <img src="{site}/email-logo.png" width="28" height="28" alt=""
            style="vertical-align:middle;border:0;">
          <span style="font-family:{FONT};font-size:20px;font-weight:700;vertical-align:middle;
            letter-spacing:-0.01em;color:{INK};">&nbsp;NeverDisc</span>
        </a>
      </td></tr>
      <tr><td style="background:#ffffff;border:1px solid {LINE};border-radius:14px;
        padding:36px 32px;font-family:{FONT};color:{INK};">
        {body}
      </td></tr>
      <tr><td style="padding:20px 4px 0;font-family:{FONT};font-size:12px;line-height:1.6;
        color:{MUTED};text-align:center;">
        NeverDisc &middot; Every disc deserves a shelf<br>
        <a href="{site}/privacy" style="color:{MUTED};">Privacy policy</a>
      </td></tr>
    </table>
  </td></tr>
</table>
</body>
</html>"""


def password_reset(link: str, site: str) -> tuple[str, str, str]:
    subject = "Reset your NeverDisc password"
    text = (
        "Reset your NeverDisc password\n\n"
        "Someone (hopefully you) asked to reset the password for your NeverDisc account.\n\n"
        f"Choose a new password here (the link works once, for 1 hour):\n{link}\n\n"
        "If it wasn't you, ignore this email: your password stays the same.\n\n"
        "NeverDisc - Every disc deserves a shelf"
    )
    safe_link = escape(link, quote=True)
    body = f"""
        <h1 style="margin:0 0 12px;font-size:24px;line-height:1.25;font-weight:700;
          letter-spacing:-0.02em;color:{INK};">Reset your password</h1>
        <p style="margin:0 0 24px;font-size:16px;line-height:1.55;color:{INK};">
          Someone (hopefully you) asked to reset the password for your NeverDisc account.
          Click the button to choose a new one.
        </p>
        <table role="presentation" cellpadding="0" cellspacing="0" border="0">
          <tr><td style="border-radius:10px;background:{ACCENT};">
            <a href="{safe_link}" style="display:inline-block;padding:14px 26px;
              font-family:{FONT};font-size:16px;font-weight:700;color:#ffffff;
              text-decoration:none;border-radius:10px;">Choose a new password</a>
          </td></tr>
        </table>
        <p style="margin:24px 0 0;font-size:14px;line-height:1.55;color:{MUTED};">
          The link works once, for 1 hour. If it wasn't you, ignore this email:
          your password stays the same.
        </p>
        <p style="margin:24px 0 0;padding-top:20px;border-top:1px solid {LINE};font-size:12px;
          line-height:1.55;color:{MUTED};word-break:break-all;">
          Button not working? Copy this link into your browser:<br>
          <a href="{safe_link}" style="color:{ACCENT};">{safe_link}</a>
        </p>"""
    html = _layout(site, "Choose a new password. The link works once, for 1 hour.", body)
    return subject, text, html


def confirm_email(link: str, site: str, changing: bool = False) -> tuple[str, str, str]:
    """Sent at sign-up, and to the new address when someone changes their email."""
    if changing:
        subject = "Confirm your new NeverDisc email"
        heading = "Confirm your new email"
        intro = (
            "You asked to change the email for your NeverDisc account to this address. "
            "Click the button to confirm it; until then your old email stays in use."
        )
        ignore = "If it wasn't you, ignore this email and nothing will change."
        button = "Confirm new email"
    else:
        subject = "Confirm your NeverDisc email"
        heading = "Welcome to NeverDisc"
        intro = (
            "Thanks for signing up. Confirm this is your email address and you'll be logged "
            "straight in to start your shelf."
        )
        ignore = "If you didn't sign up, ignore this email and no account will be activated."
        button = "Confirm my email"
    text = (
        f"{heading}\n\n{intro}\n\n"
        f"Confirm here (the link works once, for 24 hours):\n{link}\n\n{ignore}\n\n"
        "NeverDisc - Every disc deserves a shelf"
    )
    safe_link = escape(link, quote=True)
    body = f"""
        <h1 style="margin:0 0 12px;font-size:24px;line-height:1.25;font-weight:700;
          letter-spacing:-0.02em;color:{INK};">{escape(heading)}</h1>
        <p style="margin:0 0 24px;font-size:16px;line-height:1.55;color:{INK};">
          {escape(intro)}
        </p>
        <table role="presentation" cellpadding="0" cellspacing="0" border="0">
          <tr><td style="border-radius:10px;background:{ACCENT};">
            <a href="{safe_link}" style="display:inline-block;padding:14px 26px;
              font-family:{FONT};font-size:16px;font-weight:700;color:#ffffff;
              text-decoration:none;border-radius:10px;">{escape(button)}</a>
          </td></tr>
        </table>
        <p style="margin:24px 0 0;font-size:14px;line-height:1.55;color:{MUTED};">
          The link works once, for 24 hours. {escape(ignore)}
        </p>
        <p style="margin:24px 0 0;padding-top:20px;border-top:1px solid {LINE};font-size:12px;
          line-height:1.55;color:{MUTED};word-break:break-all;">
          Button not working? Copy this link into your browser:<br>
          <a href="{safe_link}" style="color:{ACCENT};">{safe_link}</a>
        </p>"""
    html = _layout(site, f"{heading}. The link works once, for 24 hours.", body)
    return subject, text, html
