import { useState } from "react";

import { useAuth } from "../auth";
import { DemoButton } from "../components/DemoButton";
import { Link } from "../router";

const FEATURES = [
  {
    title: "Search films and TV",
    text: "Type a title and pick it from the results. Cover, year, genres and runtime fill in for you.",
  },
  {
    title: "Snap your shelf",
    text: "Take a photo of a row of spines. NeverDisc reads the titles and adds them all at once.",
  },
  {
    title: "See your collection",
    text: "Your discs on a shelf, with the cast and story a click away, and stats on what you own.",
  },
];

export function HomePage() {
  const { user } = useAuth();
  const [deleted] = useState(
    () => new URLSearchParams(window.location.search).get("account") === "deleted",
  );

  return (
    <main className="home">
      {deleted && !user && (
        <p className="deleted-notice" role="status">
          Your account and everything in it have been deleted. Thanks for using NeverDisc.
        </p>
      )}
      <section className="hero">
        <p className="eyebrow">Your DVD and TV box sets, catalogued</p>
        <h1>Every disc you own, on one shelf.</h1>
        <p className="lede">
          NeverDisc keeps track of the films and TV shows you own on disc. Add them by searching
          or snapping a photo of your shelf, find any of them in seconds, and see what your collection says
          about your taste.
        </p>
        <div className="hero-actions">
          {user ? (
            <Link to="/dashboard/collection" className="button primary large">
              Go to my collection
            </Link>
          ) : (
            <>
              <Link to="/signup" className="button primary large">
                Create a free account
              </Link>
              <DemoButton className="button secondary large" />
            </>
          )}
        </div>
        {!user && (
          <p className="muted demo-hint">
            The demo opens a sample shelf you can change freely. No sign-up needed.
          </p>
        )}
      </section>

      <ul className="features">
        {FEATURES.map((feature) => (
          <li key={feature.title}>
            <h2>{feature.title}</h2>
            <p className="muted">{feature.text}</p>
          </li>
        ))}
      </ul>

      <footer className="footnote">
        Film and TV details and covers come from TMDB. This product uses the TMDB API but is not
        endorsed or certified by TMDB. <Link to="/privacy">Privacy policy</Link>
      </footer>
    </main>
  );
}
