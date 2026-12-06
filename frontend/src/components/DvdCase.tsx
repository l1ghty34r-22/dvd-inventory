import type { CSSProperties } from "react";

import type { DiscFormat, InventoryItem } from "../api";
import { Link, rememberOpenedFrom } from "../router";

/** The coloured band across the top of Blu-ray and 4K cases. DVDs have none. */
export function FormatBand({ format }: { format: DiscFormat }) {
  if (format === "dvd") return null;
  return (
    <span className={`format-band format-${format}`} aria-hidden="true">
      {format === "uhd" ? "4K Ultra HD" : "Blu-ray"}
    </span>
  );
}

/** A stable hue per title, so films without a poster still get their own cover colour. */
export function hueFor(title: string): number {
  let hash = 0;
  for (const char of title) hash = (hash * 31 + char.charCodeAt(0)) % 360;
  return hash;
}

export function CaseCover({ title, posterUrl }: { title: string; posterUrl: string | null }) {
  return posterUrl ? (
    <img src={posterUrl} alt="" loading="lazy" />
  ) : (
    <div className="case-blank" style={{ "--hue": hueFor(title) } as CSSProperties}>
      {title}
    </div>
  );
}

/** One disc standing on the shelf. The whole case is a link to the disc's own page. */
export function DvdCase({ item }: { item: InventoryItem }) {
  const { movie } = item;
  const kind = movie.media_type === "tv" ? "TV series" : null;
  const formatName = item.format === "uhd" ? "4K" : item.format === "bluray" ? "Blu-ray" : null;
  const details = [movie.year, kind, formatName].filter(Boolean).join(" · ");

  return (
    <li className="slot">
      <Link
        to={`/dashboard/disc/${item.id}`}
        className="slot-button"
        onClick={rememberOpenedFrom}
        aria-label={`${movie.title}${movie.year ? ` (${movie.year})` : ""}: show details`}
      >
        <span className="slot-ledge">
          <span className="case">
            <FormatBand format={item.format} />
            <CaseCover title={movie.title} posterUrl={movie.poster_url} />
          </span>
        </span>
        <span className="slot-label">
          <strong>{movie.title}</strong>
          {details && <span className="muted">{details}</span>}
        </span>
      </Link>
    </li>
  );
}
