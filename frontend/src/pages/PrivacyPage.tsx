import { Link } from "../router";

const UPDATED = "30 November 2026";

/** The privacy policy. Kept short and specific to what NeverDisc actually does. */
export function PrivacyPage() {
  return (
    <main className="legal">
      <Link to="/" className="text-button back-link">
        ← Back to the home page
      </Link>
      <h1>Privacy policy</h1>
      <p className="muted">Last updated {UPDATED}</p>

      <p>
        NeverDisc is a small app for keeping track of the DVDs, Blu-rays and 4K discs you own. This
        page explains what it stores about you, why, and who else is involved.
      </p>

      <h2>What we store</h2>
      <ul>
        <li>
          <strong>Your account:</strong> your email address and your password. The password is
          stored only as a secure hash, never as the password itself.
        </li>
        <li>
          <strong>Your collection:</strong> the films and TV shows you add, with the format,
          condition, where you keep each disc, and when you added it.
        </li>
        <li>
          <strong>Your profile, if you add one:</strong> a short bio and a profile picture.
        </li>
        <li>
          <strong>Security settings, if you turn them on:</strong> the secret for two-factor
          authentication and hashed one-time recovery codes.
        </li>
        <li>
          <strong>Email confirmation:</strong> whether your email address is confirmed, and a
          hashed, single-use token for each confirmation link, which expires after 24 hours.
        </li>
        <li>
          <strong>Password resets:</strong> a hashed, single-use token for each reset link, which
          expires after one hour.
        </li>
      </ul>
      <p>
        Your browser keeps a login token so you stay logged in. NeverDisc uses no advertising, no
        tracking cookies and no analytics, and never sells or shares your data for marketing.
      </p>

      <h2>Services NeverDisc uses</h2>
      <ul>
        <li>
          <strong>The Movie Database (TMDB):</strong> when you search for a title, the search text
          is sent to TMDB to find films and shows, their covers, cast and details.
        </li>
        <li>
          <strong>Anthropic (Claude):</strong> when you add discs from a photo, the photo is sent
          to Anthropic&apos;s Claude AI to read the titles on the cases. NeverDisc doesn&apos;t
          keep the photo; it only counts how many you&apos;ve sent today, for the daily limit.
          Please photograph discs, not people or anything private.
        </li>
        <li>
          <strong>Google (Gmail):</strong> confirmation and password reset emails are sent through
          the Gmail API from NeverDisc&apos;s own account. Only your email address and the link
          are sent. NeverDisc does not access your Google account or any of your Google data.
        </li>
        <li>
          <strong>Hosting:</strong> the app and its database run on cloud hosting providers, who
          store the data above on NeverDisc&apos;s behalf.
        </li>
      </ul>
      <p>
        None of these services receive your password, and searches and photos are not linked to
        your name or email.
      </p>

      <h2>Your choices</h2>
      <ul>
        <li>Change your email, password, bio or picture at any time in Settings.</li>
        <li>Remove any disc from your shelf, or remove your profile picture, whenever you like.</li>
        <li>
          Delete your account and everything in it yourself, at any time, in Settings under
          Delete account. It is removed straight away.
        </li>
      </ul>

      <h2>Changes</h2>
      <p>
        If this policy changes, the date at the top will change with it. Questions? Reply to any
        email from NeverDisc.
      </p>
    </main>
  );
}
