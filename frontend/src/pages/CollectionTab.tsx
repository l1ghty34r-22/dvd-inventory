import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { AddDvdDialog } from "../components/AddDvdDialog";
import { ShelfIcon } from "../components/AppIcon";
import { Link } from "../router";
import { DvdCase } from "../components/DvdCase";
import { TitleDetailsDialog } from "../components/TitleDetailsDialog";
import { useDebounced } from "../components/useDebounced";

export function CollectionTab() {
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  const [openItemId, setOpenItemId] = useState<number | null>(null);

  const query = useDebounced(search.trim(), 250);
  // Only used to tell an empty shelf apart (shared with the Profile tab, so usually cached).
  const profile = useQuery({ queryKey: ["inventory", "profile"], queryFn: api.profile });
  // The shelf, 60 discs at a time: each page starts after the last disc of the one before.
  const inventory = useInfiniteQuery({
    queryKey: ["inventory", "list", query],
    queryFn: ({ pageParam }) => api.listInventory(query, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    placeholderData: keepPreviousData,
  });

  const shelfIsEmpty = profile.data?.total_discs === 0;
  const items = inventory.data?.pages.flatMap((page) => page.items) ?? [];
  const total = inventory.data?.pages[0]?.total ?? 0;

  // Load the next page when the end of the shelf scrolls into view.
  const end = useRef<HTMLDivElement>(null);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = inventory;
  useEffect(() => {
    const marker = end.current;
    if (!marker || !hasNextPage) return;
    const watcher = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && !isFetchingNextPage) void fetchNextPage();
      },
      { rootMargin: "600px" },
    );
    watcher.observe(marker);
    return () => watcher.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  return (
    <>
      <div className="section-head">
        <div>
          <h1>Collection</h1>
          <p className="muted">Click a case to see the story, cast and your copy's details.</p>
        </div>
        <button type="button" className="button primary" onClick={() => setAdding(true)}>
          <ShelfIcon /> Add to shelf
        </button>
      </div>

      {shelfIsEmpty ? (
        <section className="empty">
          <div className="empty-ledge" aria-hidden="true" />
          <h2>Nothing on the shelf yet</h2>
          <p className="muted">
            Search for a film or TV show you own, or snap a photo of your shelf, and it goes straight on,
            cover and all.
          </p>
          <div className="empty-actions">
            <button
              type="button"
              className="button primary"
              onClick={() => setAdding(true)}
            >
              <ShelfIcon /> Add to shelf
            </button>
            <Link to="/dashboard/explore" className="button secondary">
              Explore titles
            </Link>
          </div>
        </section>
      ) : (
        <>
          <div className="toolbar">
            <input
              type="search"
              placeholder="Find a title on your shelf"
              aria-label="Find a title on your shelf"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {inventory.isPending && <p className="muted">Loading your shelf…</p>}
          {inventory.isError && (
            <p className="error">Could not load your shelf: {inventory.error.message}</p>
          )}
          {inventory.data && items.length === 0 && query && (
            <p className="muted">Nothing on your shelf matches “{query}”.</p>
          )}

          <ul className="shelf">
            {items.map((item) => (
              <DvdCase key={item.id} item={item} onOpen={() => setOpenItemId(item.id)} />
            ))}
          </ul>

          <div ref={end} className="shelf-more" aria-live="polite">
            {hasNextPage && (
              <>
                <p className="muted">
                  Showing {items.length} of {total}.
                </p>
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => void fetchNextPage()}
                  disabled={isFetchingNextPage}
                >
                  {isFetchingNextPage ? "Loading…" : "Show more"}
                </button>
              </>
            )}
            {inventory.isFetchNextPageError && (
              <p className="error">Couldn't load more: {inventory.error?.message}</p>
            )}
          </div>
        </>
      )}

      <AddDvdDialog open={adding} onClose={() => setAdding(false)} />
      <TitleDetailsDialog itemId={openItemId} onClose={() => setOpenItemId(null)} />
    </>
  );
}
