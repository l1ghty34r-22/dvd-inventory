import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { api, ApiError, CONDITIONS, FORMAT_LABELS } from "../api";
import type {
  DiscFormat,
  InventoryItem,
  MediaType,
  MovieSearchResult,
  NewInventoryItem,
  PhotoScanResult,
  TitlePreview,
} from "../api";
import { shrinkPhoto } from "../imageResize";
import { CaseCover } from "./DvdCase";
import { PhotoReview } from "./PhotoReview";
import { TitleBody, TitleHeader } from "./TitleInfo";

function useDebounced(value: string, delayMs: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}

const kindLabel = (mediaType: MediaType) => (mediaType === "tv" ? "TV series" : "Film");
const resultKey = (r: { media_type: string; tmdb_id: number | null }) => `${r.media_type}:${r.tmdb_id}`;
const MANUAL_FORM = "add-by-hand";

const FORMATS: { value: DiscFormat; label: string }[] = [
  { value: "dvd", label: "DVD" },
  { value: "bluray", label: "Blu-ray" },
  { value: "uhd", label: "4K Ultra HD" },
];

/** A camera, for the "photo of your shelf" button. */
function CameraIcon() {
  return (
    <svg width="24" height="20" viewBox="0 0 24 20" aria-hidden="true" focusable="false">
      <path
        d="M3 5.5h3.6L8.4 3h7.2l1.8 2.5H21a1 1 0 0 1 1 1V17a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V6.5a1 1 0 0 1 1-1z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="11.5" r="3.8" fill="none" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}

/** The "+" on each search result. */
function PlusIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 18 18" aria-hidden="true" focusable="false">
      <path d="M9 3v12M3 9h12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

/** Three buttons, one per disc format. Picking one adds the title in that format. */
function FormatPicker({
  label,
  disabled,
  onPick,
  onCancel,
}: {
  label: string;
  disabled: boolean;
  onPick: (format: DiscFormat) => void;
  onCancel?: () => void;
}) {
  return (
    <div className="format-picker" role="group" aria-label={label}>
      <span className="format-picker-label">{label}</span>
      <div className="format-picker-buttons">
        {FORMATS.map((f) => (
          <button
            key={f.value}
            type="button"
            className="format-choice"
            onClick={() => onPick(f.value)}
            disabled={disabled}
          >
            {f.label}
          </button>
        ))}
        {onCancel && (
          <button type="button" className="text-button format-cancel" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </div>
  );
}

type TitleFields = Omit<NewInventoryItem, "location" | "format">;

interface Target {
  media_type: MediaType;
  tmdb_id: number;
}

interface Props {
  open: boolean;
  onClose: () => void;
}

export function AddDvdDialog({ open, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog ref={ref} className="add-dialog" onClose={onClose} aria-labelledby="add-dialog-title">
      {/* Mounted only while open, so it starts fresh each time. */}
      {open && <AddDvdBody onClose={onClose} />}
    </dialog>
  );
}

function AddDvdBody({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [term, setTerm] = useState("");
  const [manual, setManual] = useState(false);
  const [year, setYear] = useState("");
  // Set in the "Add to my collection" box on the right; kept between adds so a run of discs
  // for the same shelf only needs it typed once.
  const [condition, setCondition] = useState("");
  const [location, setLocation] = useState("");
  // Everything added while this popup is open, newest first, so you can see (and undo) it.
  const [added, setAdded] = useState<InventoryItem[]>([]);
  const addedKeys = added.map((item) => resultKey(item.movie));
  // The search result whose "+" was pressed: it shows the format buttons.
  const [pickingKey, setPickingKey] = useState<string | null>(null);

  // When set, the left side shows that title's page instead of the search.
  const [target, setTarget] = useState<Target | null>(null);
  // The titles read off a photo, shown for review instead of the search.
  const [photo, setPhoto] = useState<PhotoScanResult | null>(null);
  const photoInput = useRef<HTMLInputElement>(null);

  const query = useDebounced(term.trim(), 300);
  const search = useQuery({
    queryKey: ["movie-search", query],
    queryFn: () => api.searchMovies(query),
    enabled: query.length >= 2 && !manual && !target && !photo,
    retry: false,
  });

  // Whether the photo button shows (the server has a key), and how many photos are left today.
  const photoStatus = useQuery({
    queryKey: ["photo-scan-status"],
    queryFn: api.photoScanStatus,
    staleTime: 60_000,
  });
  const photoEnabled = photoStatus.data?.enabled ?? false;
  const scansLeft = photoStatus.data?.scans_left ?? 0;

  const readPhoto = useMutation({
    mutationFn: async (file: File) => api.scanPhoto(await shrinkPhoto(file)),
    onSuccess: (result) => {
      setPhoto(result);
      setTarget(null);
      queryClient.setQueryData(["photo-scan-status"], {
        ...photoStatus.data,
        scans_left: result.scans_left,
      });
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ["photo-scan-status"] }),
  });

  // Adds every ticked title from the photo review, one after another.
  const addMany = useMutation({
    mutationFn: async (items: NewInventoryItem[]) => {
      const done: InventoryItem[] = [];
      try {
        for (const item of items) done.push(await api.addItem(item));
      } finally {
        // Keep what did get added, even if one failed part way. Shelf order, at the top.
        const batch = [...done];
        if (batch.length) setAdded((list) => [...batch, ...list]);
        void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      }
      return done;
    },
    onSuccess: () => setPhoto(null),
  });
  // 503 means the server has no TMDB key, so only typing the details in will work.
  const searchUnavailable = search.error instanceof ApiError && search.error.status === 503;
  const showManual = manual || searchUnavailable;

  const preview = useQuery({
    queryKey: ["inventory", "preview", target?.media_type, target?.tmdb_id],
    queryFn: () => api.previewTitle(target!.media_type, target!.tmdb_id),
    enabled: target !== null,
  });

  const addItem = useMutation({
    mutationFn: api.addItem,
    onSuccess: (item) => {
      setAdded((list) => [item, ...list]);
      setPickingKey(null);
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    },
  });

  const undo = useMutation({
    mutationFn: (id: number) => api.deleteItem(id),
    onSuccess: (_, id) => {
      setAdded((list) => list.filter((item) => item.id !== id));
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    },
  });

  const targetAdded = target !== null && addedKeys.includes(resultKey(target));

  function openTitle(next: Target) {
    setTarget(next);
    setPickingKey(null);
    addItem.reset();
  }

  // Condition and shelf from the box on the right (title pages and hand entry).
  const copyDetails = {
    condition: condition || null,
    location: location.trim() || null,
  };

  function addTitle(
    movie: MovieSearchResult | TitlePreview,
    format: DiscFormat,
    extra: { condition?: string | null; location?: string | null } = {},
  ) {
    const fields: TitleFields = {
      title: movie.title,
      year: movie.year,
      tmdb_id: movie.tmdb_id,
      media_type: movie.media_type,
      poster_url: movie.poster_url,
    };
    addItem.mutate({ ...fields, ...extra, format });
  }

  function addManually(format: DiscFormat) {
    if (!term.trim()) return;
    addItem.mutate(
      { title: term.trim(), year: year ? Number(year) : null, format, ...copyDetails },
      {
        onSuccess: () => {
          setTerm("");
          setYear("");
        },
      },
    );
  }

  function handleSubmit(event: FormEvent) {
    // Enter in the search box does nothing: adding is done with the format buttons.
    event.preventDefault();
  }

  function backToSearch() {
    setTarget(null);
    addItem.reset();
  }

  function choosePhoto() {
    readPhoto.reset();
    addMany.reset();
    photoInput.current?.click();
  }

  function photoChosen(file: File | undefined) {
    if (photoInput.current) photoInput.current.value = ""; // so the same photo can be picked again
    if (file) readPhoto.mutate(file);
  }

  function searchFromPhoto(title: string) {
    setPhoto(null);
    setManual(false);
    setTerm(title);
  }

  // The right-hand column only appears once it has something to show.
  const showSide = target !== null || (showManual && !photo) || added.length > 0;

  const addError = addItem.isError && (
    <p className="error">Could not add it: {addItem.error.message}</p>
  );

  return (
    <div className="add-layout">
      <header className="add-head">
        <h2 id="add-dialog-title">Every Disc Deserves a Shelf</h2>
        {/* On a title's page, the ways out of it live here, up top. */}
        <div className="add-head-actions">
          {target && (
            <button type="button" className="button secondary head-button" onClick={backToSearch}>
              ← Back to search
            </button>
          )}
        </div>
        <button type="button" className="close-button" onClick={onClose} aria-label="Close">
          ×
        </button>
      </header>

      {/* Between the fixed header and footer: this part scrolls. Until there is a title to add
          or something added, it is just the search (no right-hand column). */}
      <div className={showSide ? "add-body" : "add-body search-only"}>
        {/* Left: find the title and add it */}
        <div className="add-main">
          {/* Picks a photo: on a phone, the browser offers the camera or the photo library. */}
          <input
            ref={photoInput}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => photoChosen(e.target.files?.[0])}
          />
          {target ? (
            <>
              {preview.isPending && <p className="muted">Loading…</p>}
              {preview.isError && (
                <p className="error">Could not load this title: {preview.error.message}</p>
              )}
              {preview.data && <TitleHeader title={preview.data} details={preview.data.details} />}
              {preview.data && <TitleBody details={preview.data.details} />}
            </>
          ) : photo ? (
            <PhotoReview
              result={photo}
              adding={addMany.isPending}
              error={addMany.isError ? `Could not add them all: ${addMany.error.message}` : null}
              onAdd={(items) => addMany.mutate(items)}
              onSearch={searchFromPhoto}
              onAnotherPhoto={choosePhoto}
              onCancel={() => setPhoto(null)}
            />
          ) : (
            <>
              <form id={MANUAL_FORM} className="add-dialog-fields" onSubmit={handleSubmit}>
                <div>
                  <label htmlFor="title-search">Film or TV show</label>
                  <div className="search-row">
                    <input
                      id="title-search"
                      type="search"
                      value={term}
                      onChange={(e) => setTerm(e.target.value)}
                      placeholder={showManual ? "Title" : "Search a film or TV show"}
                      autoFocus
                      autoComplete="off"
                    />
                    {photoEnabled && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={choosePhoto}
                        disabled={readPhoto.isPending || scansLeft === 0}
                        aria-label="Add from a photo of your shelf"
                        title={
                          scansLeft === 0
                            ? "No photo scans left today"
                            : "Photo of your shelf (spines) or a cover"
                        }
                      >
                        <CameraIcon />
                      </button>
                    )}
                  </div>
                  {!searchUnavailable && (
                    <button
                      type="button"
                      className="text-button small-link"
                      onClick={() => setManual(!manual)}
                    >
                      {manual ? "Search instead" : "Not listed? Add it by hand"}
                    </button>
                  )}
                </div>
                {showManual && (
                  <>
                    <label>
                      Year (optional)
                      <input
                        type="number"
                        min={1880}
                        max={2100}
                        value={year}
                        onChange={(e) => setYear(e.target.value)}
                      />
                    </label>
                    <p className="muted small-note">
                      Pick the condition, shelf and format on the right to add it.
                    </p>
                  </>
                )}
              </form>

              <div className="photo-messages" aria-live="polite">
                {readPhoto.isPending && (
                  <p className="photo-reading">
                    <span className="spinner" aria-hidden="true" /> Reading your photo… this takes
                    a few seconds.
                  </p>
                )}
                {readPhoto.isError && <p className="error">{readPhoto.error.message}</p>}
                {photoEnabled && !readPhoto.isPending && !term.trim() && !showManual && (
                  <p className="muted small-note">
                    {scansLeft > 0
                      ? "Tip: tap the camera and take a photo of your shelf to add a whole row of discs at once."
                      : `You've used today's ${photoStatus.data?.daily_limit} photo scans. Search by title, or try again tomorrow.`}
                  </p>
                )}
              </div>

              {searchUnavailable && (
                <p className="muted">
                  Title search is switched off because the server has no TMDB key. Type the details
                  in, then pick the format to add it.
                </p>
              )}

              {!showManual && (
                <div className="add-results">
                  {search.isFetching && <p className="muted">Searching…</p>}
                  {search.isError && !searchUnavailable && (
                    <p className="error">
                      Search failed: {search.error.message}. Try again in a moment.
                    </p>
                  )}
                  {addError}
                  {search.data && search.data.length === 0 && (
                    <p className="muted">
                      No films or TV shows match “{query}”. Check the spelling, or add it by hand.
                    </p>
                  )}
                  {search.data && search.data.length > 0 && (
                    <ul className="results">
                      {search.data.map((movie) => {
                        const key = resultKey(movie);
                        const isAdded = addedKeys.includes(key);
                        const picking = pickingKey === key;
                        const name = `${movie.title} (${kindLabel(movie.media_type)}${movie.year ? `, ${movie.year}` : ""})`;
                        return (
                          <ResultRow
                            key={key}
                            movie={movie}
                            added={isAdded}
                            onOpen={() => openTitle(movie)}
                            below={
                              picking && (
                                <FormatPicker
                                  label="Add as:"
                                  disabled={addItem.isPending}
                                  onPick={(format) => addTitle(movie, format)}
                                  onCancel={() => setPickingKey(null)}
                                />
                              )
                            }
                          >
                            <button
                              type="button"
                              className={picking ? "add-icon-button open" : "add-icon-button"}
                              onClick={() => setPickingKey(picking ? null : key)}
                              aria-expanded={picking}
                              aria-label={
                                isAdded ? `Add another copy of ${name}` : `Add ${name}`
                              }
                              title={isAdded ? "Add another copy" : "Add to my collection"}
                            >
                              <PlusIcon />
                            </button>
                          </ResultRow>
                        );
                      })}
                    </ul>
                  )}
                </div>
              )}
            </>
          )}
        </div>

        {/* Right: only what you have added while this popup is open */}
        {showSide && (
        <aside className="add-side" aria-label="Your copy and what you added to your shelf">
          {/* On a title's page or in hand entry: how to add it, with condition and shelf. */}
          {(preview.data || (showManual && !target && !photo)) && (
            <section className="side-add" aria-live="polite">
              <h3>{target ? "Add to my collection" : "Add it by hand"}</h3>
              {target && preview.data && (
                targetAdded ? (
                  <p className="confirm side-msg">
                    <strong>Added {preview.data.title}.</strong>
                  </p>
                ) : (
                  preview.data.owned_count > 0 && (
                    <p className="muted side-msg">
                      You already own{" "}
                      {preview.data.owned_count === 1
                        ? "a copy"
                        : `${preview.data.owned_count} copies`}
                      .
                    </p>
                  )
                )
              )}
              <label>
                Condition
                <select value={condition} onChange={(e) => setCondition(e.target.value)}>
                  <option value="">Not set</option>
                  {CONDITIONS.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Where it is
                <input
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="e.g. Shelf A"
                  maxLength={100}
                />
              </label>
              <FormatPicker
                label={
                  target && preview.data && (targetAdded || preview.data.owned_count > 0)
                    ? "Add another copy as:"
                    : "Add as:"
                }
                disabled={addItem.isPending || (!target && !term.trim())}
                onPick={(format) =>
                  target && preview.data
                    ? addTitle(preview.data, format, copyDetails)
                    : addManually(format)
                }
              />
              {addError}
            </section>
          )}

          <h3>
            Added to shelf
            {added.length > 0 && <span className="added-count">{added.length}</span>}
          </h3>
          {undo.isError && <p className="error">Could not undo it: {undo.error.message}</p>}
          {added.length === 0 ? (
            <p className="muted side-empty">
              Nothing added yet. Titles you add show up here, so you can keep track.
            </p>
          ) : (
            <ul className="added-list" aria-live="polite">
              {added.map((item) => (
                <li key={item.id}>
                  <span className="case mini-case">
                    <CaseCover title={item.movie.title} posterUrl={item.movie.poster_url} />
                  </span>
                  <span className="added-text">
                    <strong>{item.movie.title}</strong>
                    <span className="muted">
                      {[item.movie.year, FORMAT_LABELS[item.format]].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => undo.mutate(item.id)}
                    disabled={undo.isPending}
                    aria-label={`Undo adding ${item.movie.title}`}
                  >
                    Undo
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
        )}
      </div>

      {/* Always visible at the bottom of the popup, however far you scroll. */}
      <footer className="add-foot">
        <button type="button" className="button primary add-done" onClick={onClose}>
          Done
        </button>
      </footer>
    </div>
  );
}

function ResultRow({
  movie,
  added = false,
  onOpen,
  below,
  children,
}: {
  movie: MovieSearchResult;
  /** Already added while this popup is open. */
  added?: boolean;
  onOpen?: () => void;
  /** Shown under the row, across its full width (the format buttons). */
  below?: ReactNode;
  children: ReactNode;
}) {
  const kind = kindLabel(movie.media_type);
  const text = (
    <>
      <strong>{movie.title}</strong>
      <span className="muted">
        {movie.year ? `${movie.year} · ${kind}` : kind}
        {added && <span className="added-tag">Added</span>}
      </span>
    </>
  );
  return (
    <li>
      {movie.poster_url ? (
        <img src={movie.poster_url} alt="" loading="lazy" />
      ) : (
        <span className="results-noposter" />
      )}
      {onOpen ? (
        <button
          type="button"
          className="results-title"
          onClick={onOpen}
          title="See the story and cast"
        >
          {text}
        </button>
      ) : (
        <span className="results-title">{text}</span>
      )}
      {children}
      {below && <div className="result-below">{below}</div>}
    </li>
  );
}
