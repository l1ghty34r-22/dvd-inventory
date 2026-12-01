import { useState } from "react";

import type {
  DiscFormat,
  MediaType,
  MovieSearchResult,
  NewInventoryItem,
  PhotoScanResult,
} from "../api";

const FORMATS: { value: DiscFormat; label: string }[] = [
  { value: "dvd", label: "DVD" },
  { value: "bluray", label: "Blu-ray" },
  { value: "uhd", label: "4K Ultra HD" },
];

const kindLabel = (mediaType: MediaType) => (mediaType === "tv" ? "TV series" : "Film");
const keyOf = (m: MovieSearchResult) => `${m.media_type}:${m.tmdb_id}`;

interface Row {
  /** The title picked for this case (the best match, or one from "Not this one?"). */
  choice: MovieSearchResult | null;
  format: DiscFormat;
  selected: boolean;
  showOthers: boolean;
}

interface Props {
  result: PhotoScanResult;
  adding: boolean;
  error: string | null;
  onAdd: (items: NewInventoryItem[]) => void;
  /** Leave the review and search for a title that wasn't matched. */
  onSearch: (title: string) => void;
  onAnotherPhoto: () => void;
  onCancel: () => void;
}

/**
 * The titles read off a photo, each with its poster, a format and a tick box. Titles already on
 * the shelf start unticked. "Add" puts every ticked one on the shelf in one go.
 */
export function PhotoReview({ result, adding, error, onAdd, onSearch, onAnotherPhoto, onCancel }: Props) {
  const [rows, setRows] = useState<Row[]>(() =>
    result.titles.map((t) => ({
      choice: t.match,
      format: t.format_guess ?? "dvd",
      selected: t.match !== null && t.owned_count === 0,
      showOthers: false,
    })),
  );
  const [location, setLocation] = useState("");

  const update = (index: number, change: Partial<Row>) =>
    setRows((list) => list.map((row, i) => (i === index ? { ...row, ...change } : row)));

  const chosen = rows.filter((row) => row.selected && row.choice);
  const found = result.titles.filter((t) => t.match).length;

  function addChosen() {
    onAdd(
      chosen.map(({ choice, format }) => ({
        title: choice!.title,
        year: choice!.year,
        tmdb_id: choice!.tmdb_id,
        media_type: choice!.media_type,
        poster_url: choice!.poster_url,
        format,
        location: location.trim() || null,
      })),
    );
  }

  if (result.titles.length === 0) {
    return (
      <section className="photo-review">
        <h3>No titles found</h3>
        <p className="muted">
          Couldn't read any titles in that photo. Try again closer up, with the spines facing
          the camera and in good light.
        </p>
        <div className="photo-review-actions">
          <button type="button" className="button primary" onClick={onAnotherPhoto}>
            Try another photo
          </button>
          <button type="button" className="button secondary" onClick={onCancel}>
            Back to search
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="photo-review" aria-labelledby="photo-review-title">
      <h3 id="photo-review-title">
        Found {found} of {result.titles.length} {result.titles.length === 1 ? "title" : "titles"}
      </h3>
      <p className="muted small-note">
        Untick anything that's wrong, check the format, then add them all.{" "}
        {result.scans_left} photo {result.scans_left === 1 ? "scan" : "scans"} left today.
      </p>

      <ul className="photo-rows">
        {result.titles.map((scanned, index) => {
          const row = rows[index];
          const choice = row.choice;
          const others = [scanned.match, ...scanned.candidates].filter(
            (m): m is MovieSearchResult => m !== null && (!choice || keyOf(m) !== keyOf(choice)),
          );
          const owned = choice && scanned.match && keyOf(choice) === keyOf(scanned.match)
            ? scanned.owned_count
            : 0;

          if (!choice) {
            return (
              <li key={index} className="photo-row unmatched">
                <span className="results-noposter" />
                <span className="photo-row-text">
                  <strong>Couldn't find “{scanned.read_title}”</strong>
                  <button
                    type="button"
                    className="text-button small-link"
                    onClick={() => onSearch(scanned.read_title)}
                  >
                    Search for it
                  </button>
                </span>
              </li>
            );
          }

          const name = `${choice.title}${choice.year ? ` (${choice.year})` : ""}`;
          return (
            <li key={index} className={row.selected ? "photo-row" : "photo-row off"}>
              <input
                type="checkbox"
                checked={row.selected}
                onChange={(e) => update(index, { selected: e.target.checked })}
                aria-label={`Add ${name}`}
              />
              {choice.poster_url ? (
                <img src={choice.poster_url} alt="" loading="lazy" />
              ) : (
                <span className="results-noposter" />
              )}
              <span className="photo-row-text">
                <strong>{choice.title}</strong>
                <span className="muted">
                  {[choice.year, kindLabel(choice.media_type)].filter(Boolean).join(" · ")}
                  {owned > 0 && <span className="added-tag">On your shelf</span>}
                </span>
                {choice.title.toLowerCase() !== scanned.read_title.toLowerCase() && (
                  <span className="muted read-as">Read as “{scanned.read_title}”</span>
                )}
                {others.length > 0 && (
                  <button
                    type="button"
                    className="text-button small-link"
                    onClick={() => update(index, { showOthers: !row.showOthers })}
                    aria-expanded={row.showOthers}
                  >
                    {row.showOthers ? "Hide other matches" : "Not this one?"}
                  </button>
                )}
              </span>
              <select
                className="photo-format"
                value={row.format}
                onChange={(e) => update(index, { format: e.target.value as DiscFormat })}
                aria-label={`Format of ${name}`}
              >
                {FORMATS.map((f) => (
                  <option key={f.value} value={f.value}>
                    {f.label}
                  </option>
                ))}
              </select>
              {row.showOthers && (
                <ul className="photo-others">
                  {others.map((other) => (
                    <li key={keyOf(other)}>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() =>
                          update(index, { choice: other, selected: true, showOthers: false })
                        }
                      >
                        {other.title}
                        {other.year ? ` (${other.year})` : ""} · {kindLabel(other.media_type)}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>

      <div className="photo-review-foot">
        <label>
          Where they are (optional)
          <input
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="e.g. Shelf A"
            maxLength={100}
          />
        </label>
        {error && <p className="error">{error}</p>}
        <div className="photo-review-actions">
          <button
            type="button"
            className="button primary"
            onClick={addChosen}
            disabled={adding || chosen.length === 0}
          >
            {adding
              ? "Adding…"
              : `Add ${chosen.length} to shelf`}
          </button>
          <button type="button" className="button secondary" onClick={onCancel} disabled={adding}>
            Cancel
          </button>
        </div>
      </div>
    </section>
  );
}
