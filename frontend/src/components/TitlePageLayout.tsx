import { useEffect } from "react";
import type { CSSProperties, ReactNode } from "react";

import type { DiscFormat, TitleDetails } from "../api";
import { DemoBanner } from "./DemoButton";
import { CaseCover } from "./DvdCase";
import { FormatRibbon, titleFacts } from "./TitleInfo";
import type { TitleBasics } from "./TitleInfo";

/**
 * The full-page layout shared by a title's page (from Explore) and a disc's page (from
 * Collection): the film's wide still behind the poster and facts, a panel of actions beside them
 * (`panel`), then whatever goes below (`children`: story and cast).
 */
export function TitlePageLayout({
  backLabel,
  onBack,
  status,
  title,
  details,
  format,
  panel,
  children,
}: {
  backLabel: string;
  onBack: () => void;
  /** Loading or error text, shown until there's a title. */
  status?: ReactNode;
  title?: TitleBasics;
  details: TitleDetails | null;
  /** A disc you own: its format ribbon across the poster's corner. */
  format?: DiscFormat;
  panel?: ReactNode;
  children?: ReactNode;
}) {
  useEffect(() => {
    if (!title) return;
    document.title = `${title.title} · NeverDisc`;
    return () => {
      document.title = "NeverDisc";
    };
  }, [title]);

  const backdrop = details?.backdrop_url;
  const heroStyle = backdrop
    ? ({ "--backdrop": `url("${backdrop}")` } as CSSProperties)
    : undefined;

  return (
    <main className="title-page">
      <section className={backdrop ? "title-hero has-backdrop" : "title-hero"} style={heroStyle}>
        <div className="title-hero-inner">
          <DemoBanner />
          <button type="button" className="text-button back-link title-back" onClick={onBack}>
            ← {backLabel}
          </button>

          {!title && status}

          {title && (
            <div className="title-hero-grid">
              <div className={format ? `case title-poster glow-${format}` : "case title-poster"}>
                {format && <FormatRibbon format={format} />}
                <CaseCover title={title.title} posterUrl={title.poster_url} />
              </div>

              <div className="title-info">
                <h1>{title.title}</h1>
                <p className="title-facts">{titleFacts(title, details).join(" · ")}</p>
                {title.genres.length > 0 && (
                  <ul className="chips" aria-label="Genres">
                    {title.genres.map((genre) => (
                      <li key={genre}>{genre}</li>
                    ))}
                  </ul>
                )}
                {details?.tagline && <p className="tagline">“{details.tagline}”</p>}
                {details && details.crew.length > 0 && (
                  <p>
                    <span className="muted">{details.crew_label} </span>
                    {details.crew.join(", ")}
                  </p>
                )}
                {panel}
              </div>
            </div>
          )}
        </div>
      </section>

      {title && children && <div className="title-page-body">{children}</div>}

      <footer className="footnote title-page-footnote">
        Film and TV details and images come from TMDB. This product uses the TMDB API but is not
        endorsed or certified by TMDB.
      </footer>
    </main>
  );
}
