import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, FORMAT_LABELS } from "../api";
import type { DiscFormat, MediaType } from "../api";
import { TitleBody } from "../components/TitleInfo";
import { TitlePageLayout } from "../components/TitlePageLayout";
import { remember, usePageMemory } from "../pageMemory";
import { HOME_TAB, Link, useBack } from "../router";

const FORMATS: DiscFormat[] = ["dvd", "bluray", "uhd"];

/** A film or show's own page, opened from Explore, with buttons to add it in each format. */
export function TitlePage({ mediaType, tmdbId }: { mediaType: MediaType; tmdbId: number }) {
  const queryClient = useQueryClient();
  const back = useBack(HOME_TAB);
  const { location } = usePageMemory();
  const [justAdded, setJustAdded] = useState<DiscFormat | null>(null);

  const preview = useQuery({
    queryKey: ["inventory", "preview", mediaType, tmdbId],
    queryFn: () => api.previewTitle(mediaType, tmdbId),
  });
  const title = preview.data;

  const add = useMutation({
    mutationFn: (format: DiscFormat) =>
      api.addItem({
        title: title!.title,
        year: title!.year,
        tmdb_id: title!.tmdb_id,
        media_type: title!.media_type,
        poster_url: title!.poster_url,
        format,
        location: location.trim() || null,
      }),
    onSuccess: (item, format) => {
      setJustAdded(format);
      // It joins the bookcase on Explore too, as if it had been added there.
      remember((s) => ({ added: [...s.added, item] }));
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["movie-search"] });
      void queryClient.invalidateQueries({ queryKey: ["trending"] });
    },
  });

  const owned = title?.owned_count ?? 0;

  return (
    <TitlePageLayout
      backLabel="Back to Explore"
      onBack={back}
      status={
        preview.isError ? (
          <p className="error">Could not load this title: {preview.error.message}</p>
        ) : (
          <p className="muted">Loading…</p>
        )
      }
      title={title}
      details={title?.details ?? null}
      panel={
        <div className="title-panel">
          <h2>Add to my shelf</h2>
          <div className="format-picker-buttons">
            {FORMATS.map((format) => (
              <button
                key={format}
                type="button"
                className="format-choice"
                disabled={add.isPending}
                onClick={() => add.mutate(format)}
              >
                {FORMAT_LABELS[format]}
              </button>
            ))}
          </div>
          <div aria-live="polite">
            {justAdded && !add.isPending && !add.isError && (
              <p className="confirm">
                Added to your shelf as {FORMAT_LABELS[justAdded]}.{" "}
                <Link to="/dashboard/collection">See my collection</Link>
              </p>
            )}
            {!justAdded && owned > 0 && (
              <p className="muted">You already own {owned === 1 ? "a copy" : `${owned} copies`}.</p>
            )}
            {add.isError && <p className="error">Could not add it: {add.error.message}</p>}
          </div>
        </div>
      }
    >
      {title && <TitleBody details={title.details} />}
    </TitlePageLayout>
  );
}
