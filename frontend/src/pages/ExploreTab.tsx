import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api, ApiError, FORMAT_LABELS } from "../api";
import type { DiscFormat, InventoryItem, MediaType, MovieSearchResult, NewInventoryItem } from "../api";
import { CameraIcon, PlusIcon, ShelfIcon } from "../components/AppIcon";
import { CaseCover, FormatBand } from "../components/DvdCase";
import { PhotoReview } from "../components/PhotoReview";
import { TitleBody, TitleHeader } from "../components/TitleInfo";
import { useDebounced } from "../components/useDebounced";
import { usePhotoScan } from "../components/usePhotoScan";
import { Link } from "../router";

const FORMATS: { value: DiscFormat; short: string }[] = [
  { value: "dvd", short: "DVD" },
  { value: "bluray", short: "Blu-ray" },
  { value: "uhd", short: "4K" },
];
// Cases per plank on the shelf on the right.
const PER_ROW = 4;
const kindLabel = (mediaType: MediaType) => (mediaType === "tv" ? "TV series" : "Film");
const keyOf = (r: { media_type: string; tmdb_id: number | null }) => `${r.media_type}:${r.tmdb_id}`;

/**
 * A whole page for adding discs: search (or browse what's trending, or photograph a shelf) on
 * the left; on the right, a shelf that fills up with everything added while you're here.
 */
export function ExploreTab() {
  const queryClient = useQueryClient();
  const [term, setTerm] = useState("");
  const query = useDebounced(term.trim(), 300);
  const searching = query.length >= 2;
  const [manual, setManual] = useState(false);
  const [openTitle, setOpenTitle] = useState<MovieSearchResult | null>(null);
  // Everything added on this visit, in the order it went on the shelf.
  const [added, setAdded] = useState<InventoryItem[]>([]);
  // "Where they go", applied to each disc added from here.
  const [location, setLocation] = useState("");
  // Phones: the shelf is a sheet that slides up from the bar at the bottom.
  const [sheetOpen, setSheetOpen] = useState(false);

  const scan = usePhotoScan((items) => setAdded((list) => [...list, ...items]));

  const search = useQuery({
    queryKey: ["movie-search", query],
    queryFn: () => api.searchMovies(query),
    enabled: searching && !scan.result,
    retry: false,
  });
  const trending = useQuery({
    queryKey: ["trending"],
    queryFn: api.trending,
    enabled: !searching,
    staleTime: 10 * 60_000,
    retry: false,
  });
  const list = searching ? search : trending;
  // 503: the server has no TMDB key, so typing a title in is the only way.
  const searchOff = list.error instanceof ApiError && list.error.status === 503;

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    // Search and trending show "On your shelf"; refetch them so it's up to date.
    void queryClient.invalidateQueries({ queryKey: ["movie-search"] });
    void queryClient.invalidateQueries({ queryKey: ["trending"] });
  };

  const addItem = useMutation({
    mutationFn: (item: NewInventoryItem) =>
      api.addItem({ ...item, location: location.trim() || null }),
    onSuccess: (item) => {
      setAdded((list) => [...list, item]);
      refresh();
    },
  });

  const undo = useMutation({
    mutationFn: (id: number) => api.deleteItem(id),
    onSuccess: (_, id) => {
      setAdded((list) => list.filter((item) => item.id !== id));
      refresh();
    },
  });

  function addTitle(movie: MovieSearchResult, format: DiscFormat) {
    addItem.mutate({
      title: movie.title,
      year: movie.year,
      tmdb_id: movie.tmdb_id,
      media_type: movie.media_type,
      poster_url: movie.poster_url,
      format,
    });
  }

  const results = list.data ?? [];

  return (
    <div className="explore">
      <div className="explore-main">
        <div className="section-head">
          <div>
            <h1>Explore</h1>
            <p className="muted">
              Find the films and TV shows you own and put them on your shelf.
            </p>
          </div>
        </div>

        <div className="explore-search">
          <input
            type="search"
            value={term}
            onChange={(e) => {
              setTerm(e.target.value);
              scan.clear();
            }}
            placeholder="Search films and TV shows"
            aria-label="Search films and TV shows"
            autoComplete="off"
          />
          {scan.enabled && (
            <button
              type="button"
              className="icon-button explore-camera"
              onClick={scan.choose}
              disabled={scan.read.isPending || scan.scansLeft === 0}
              aria-label="Add from a photo of your shelf"
              title={
                scan.scansLeft === 0
                  ? "No photo scans left today"
                  : "Photo of your shelf (spines) or a cover"
              }
            >
              <CameraIcon />
              <span>Photo</span>
            </button>
          )}
          <input
            ref={scan.fileInput}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => scan.fileChosen(e.target.files?.[0])}
          />
        </div>
        <button type="button" className="text-button small-link" onClick={() => setManual(!manual)}>
          {manual ? "Hide" : "Not listed? Add it by hand"}
        </button>
        {manual && <ByHand busy={addItem.isPending} onAdd={(item) => addItem.mutate(item)} />}

        <div aria-live="polite">
          {scan.read.isPending && (
            <p className="photo-reading">
              <span className="spinner" aria-hidden="true" /> Reading your photo… this takes a few
              seconds.
            </p>
          )}
          {scan.read.isError && <p className="error">{scan.read.error.message}</p>}
          {addItem.isError && <p className="error">Could not add it: {addItem.error.message}</p>}
        </div>

        {scan.result ? (
          <PhotoReview
            result={scan.result}
            adding={scan.addAll.isPending}
            error={
              scan.addAll.isError ? `Could not add them all: ${scan.addAll.error.message}` : null
            }
            onAdd={(items) =>
              scan.addAll.mutate(items.map((i) => ({ ...i, location: i.location ?? (location.trim() || null) })))
            }
            onSearch={(title) => {
              scan.clear();
              setTerm(title);
            }}
            onAnotherPhoto={scan.choose}
            onCancel={scan.clear}
          />
        ) : (
          <section aria-labelledby="explore-list-title">
            <h2 id="explore-list-title" className="explore-list-title">
              {searching ? `Results for “${query}”` : "Trending this week"}
            </h2>
            {list.isFetching && results.length === 0 && <p className="muted">Loading…</p>}
            {searchOff && (
              <p className="muted">
                Search is switched off on this server. Use “Add it by hand” instead.
              </p>
            )}
            {list.isError && !searchOff && (
              <p className="error">Couldn't load titles: {list.error.message}. Try again soon.</p>
            )}
            {searching && search.data?.length === 0 && (
              <p className="muted">
                No films or TV shows match “{query}”. Check the spelling, or add it by hand.
              </p>
            )}
            <ul className="explore-grid">
              {results.map((movie) => (
                <ResultCard
                  key={keyOf(movie)}
                  movie={movie}
                  busy={addItem.isPending}
                  onAdd={(format) => addTitle(movie, format)}
                  onOpen={() => setOpenTitle(movie)}
                />
              ))}
            </ul>
          </section>
        )}
      </div>

      {added.length > 0 && (
        <button type="button" className="shelf-bar" onClick={() => setSheetOpen(true)}>
          <span className="shelf-bar-covers" aria-hidden="true">
            {added.slice(-3).map((item) => (
              <span key={item.id} className="case">
                <CaseCover title={item.movie.title} posterUrl={item.movie.poster_url} />
              </span>
            ))}
          </span>
          <span className="shelf-bar-text">
            <strong>
              {added.length} added to shelf
            </strong>
            <span>Latest: {added.at(-1)!.movie.title}</span>
          </span>
          <span className="shelf-bar-view">View</span>
        </button>
      )}
      {sheetOpen && <div className="shelf-backdrop" onClick={() => setSheetOpen(false)} />}

      <ShelfPanel
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        added={added}
        location={location}
        onLocation={setLocation}
        onUndo={(id) => undo.mutate(id)}
        undoing={undo.isPending}
        undoError={undo.isError ? undo.error.message : null}
      />

      <TitleDialog
        movie={openTitle}
        busy={addItem.isPending}
        onAdd={(format) => openTitle && addTitle(openTitle, format)}
        onClose={() => setOpenTitle(null)}
      />
    </div>
  );
}

/** One search or trending result: the cover (opens the story and cast) and an Add button. */
function ResultCard({
  movie,
  busy,
  onAdd,
  onOpen,
}: {
  movie: MovieSearchResult;
  busy: boolean;
  onAdd: (format: DiscFormat) => void;
  onOpen: () => void;
}) {
  const [picking, setPicking] = useState(false);
  const owned = movie.owned_count ?? 0;
  const name = `${movie.title}${movie.year ? ` (${movie.year})` : ""}`;

  return (
    <li className="explore-card">
      <button
        type="button"
        className="explore-cover"
        onClick={onOpen}
        aria-label={`${name}: story and cast`}
      >
        <span className="case">
          <CaseCover title={movie.title} posterUrl={movie.poster_url} />
        </span>
        {owned > 0 && (
          <span className="owned-badge">On your shelf{owned > 1 ? ` ×${owned}` : ""}</span>
        )}
      </button>
      <div className="explore-card-text">
        <strong>{movie.title}</strong>
        <span className="muted">
          {[movie.year, kindLabel(movie.media_type)].filter(Boolean).join(" · ")}
        </span>
      </div>
      {picking ? (
        <div className="card-formats" role="group" aria-label={`Add ${name} as`}>
          {FORMATS.map((f) => (
            <button
              key={f.value}
              type="button"
              className="format-choice"
              disabled={busy}
              onClick={() => {
                onAdd(f.value);
                setPicking(false);
              }}
            >
              {f.short}
            </button>
          ))}
          <button
            type="button"
            className="card-formats-cancel"
            onClick={() => setPicking(false)}
            aria-label="Cancel"
          >
            ×
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="button primary card-add"
          onClick={() => setPicking(true)}
          aria-label={owned > 0 ? `Add another copy of ${name}` : `Add ${name}`}
        >
          <PlusIcon /> {owned > 0 ? "Add another" : "Add"}
        </button>
      )}
    </li>
  );
}

/** Typing in a title the search can't find. */
function ByHand({ busy, onAdd }: { busy: boolean; onAdd: (item: NewInventoryItem) => void }) {
  const [title, setTitle] = useState("");
  const [year, setYear] = useState("");

  function add(format: DiscFormat) {
    if (!title.trim()) return;
    onAdd({ title: title.trim(), year: year ? Number(year) : null, format });
    setTitle("");
    setYear("");
  }

  return (
    <form className="by-hand" onSubmit={(e: FormEvent) => e.preventDefault()}>
      <label>
        Title
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={255} />
      </label>
      <label className="by-hand-year">
        Year
        <input
          type="number"
          min={1880}
          max={2100}
          value={year}
          onChange={(e) => setYear(e.target.value)}
        />
      </label>
      <div className="by-hand-add">
        <span className="format-picker-label">Add as:</span>
        {FORMATS.map((f) => (
          <button
            key={f.value}
            type="button"
            className="format-choice"
            disabled={busy || !title.trim()}
            onClick={() => add(f.value)}
          >
            {f.short}
          </button>
        ))}
      </div>
    </form>
  );
}

/** The right-hand side: a little bookcase that fills up as you add, plus a list with Undo. */
function ShelfPanel({
  open,
  onClose,
  added,
  location,
  onLocation,
  onUndo,
  undoing,
  undoError,
}: {
  /** Phones only: whether the sheet is up. On wider screens the panel is always shown. */
  open: boolean;
  onClose: () => void;
  added: InventoryItem[];
  location: string;
  onLocation: (value: string) => void;
  onUndo: (id: number) => void;
  undoing: boolean;
  undoError: string | null;
}) {
  // Always at least two planks, so it looks like a bookcase even when empty.
  const rowCount = Math.max(2, Math.ceil(added.length / PER_ROW));
  const rows = Array.from({ length: rowCount }, (_, i) =>
    added.slice(i * PER_ROW, (i + 1) * PER_ROW),
  );
  const newest = added.at(-1)?.id;

  return (
    <aside
      className={open ? "shelf-panel open" : "shelf-panel"}
      aria-labelledby="shelf-panel-title"
    >
      <h2 id="shelf-panel-title">
        <ShelfIcon /> Adding to shelf
        {added.length > 0 && <span className="added-count">{added.length}</span>}
      </h2>
      <button type="button" className="close-button shelf-panel-close" onClick={onClose} aria-label="Close">
        ×
      </button>

      <label className="shelf-panel-location">
        Where they go (optional)
        <input
          value={location}
          onChange={(e) => onLocation(e.target.value)}
          placeholder="e.g. Living room, shelf 2"
          maxLength={100}
        />
      </label>

      <div className="bookcase">
        {rows.map((row, i) => (
          <div key={i} className="bookcase-row">
            {row.map((item) => (
              <span
                key={item.id}
                className={item.id === newest ? "bookcase-slot newest" : "bookcase-slot"}
                title={`${item.movie.title} · ${FORMAT_LABELS[item.format]}`}
              >
                <span className="case">
                  <FormatBand format={item.format} />
                  <CaseCover title={item.movie.title} posterUrl={item.movie.poster_url} />
                </span>
              </span>
            ))}
            {i === 0 && added.length === 0 && (
              <span className="bookcase-empty">Discs you add stand here.</span>
            )}
          </div>
        ))}
      </div>

      {undoError && <p className="error">Could not undo it: {undoError}</p>}
      {added.length > 0 && (
        <ol className="bookcase-list">
          {[...added].reverse().map((item) => (
            <li key={item.id}>
              <span className="bookcase-list-text">
                <strong>{item.movie.title}</strong>
                <span className="muted">
                  {[item.movie.year, FORMAT_LABELS[item.format]].filter(Boolean).join(" · ")}
                </span>
              </span>
              <button
                type="button"
                className="text-button"
                onClick={() => onUndo(item.id)}
                disabled={undoing}
                aria-label={`Undo adding ${item.movie.title}`}
              >
                Undo
              </button>
            </li>
          ))}
        </ol>
      )}

      <Link to="/dashboard/collection" className="button secondary shelf-panel-done">
        See my collection
      </Link>
    </aside>
  );
}

/** A title's story and cast, with buttons to add it in each format. */
function TitleDialog({
  movie,
  busy,
  onAdd,
  onClose,
}: {
  movie: MovieSearchResult | null;
  busy: boolean;
  onAdd: (format: DiscFormat) => void;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const open = movie !== null;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  const preview = useQuery({
    queryKey: ["inventory", "preview", movie?.media_type, movie?.tmdb_id],
    queryFn: () => api.previewTitle(movie!.media_type, movie!.tmdb_id),
    enabled: open,
  });
  const owned = preview.data?.owned_count ?? 0;

  return (
    <dialog
      ref={ref}
      className="details-dialog"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      aria-label="Title details"
    >
      {open && (
        <div className="details">
          <button type="button" className="close-button" onClick={onClose} aria-label="Close">
            ×
          </button>
          {preview.isPending && <p className="muted">Loading…</p>}
          {preview.isError && (
            <p className="error">Could not load this title: {preview.error.message}</p>
          )}
          {preview.data && (
            <>
              <TitleHeader title={preview.data} details={preview.data.details} />
              <section className="details-section">
                <h3>Add to my shelf</h3>
                {owned > 0 && (
                  <p className="muted">
                    You already own {owned === 1 ? "a copy" : `${owned} copies`}.
                  </p>
                )}
                <div className="format-picker-buttons">
                  {FORMATS.map((f) => (
                    <button
                      key={f.value}
                      type="button"
                      className="format-choice"
                      disabled={busy}
                      onClick={() => {
                        onAdd(f.value);
                        onClose();
                      }}
                    >
                      {FORMAT_LABELS[f.value]}
                    </button>
                  ))}
                </div>
              </section>
              <TitleBody details={preview.data.details} />
            </>
          )}
        </div>
      )}
    </dialog>
  );
}
