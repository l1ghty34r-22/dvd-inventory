import { useSyncExternalStore } from "react";

import type { InventoryItem } from "./api";

/**
 * What the dashboard remembers while you look at a title's or disc's page and come back: Explore's
 * search, the discs added on this visit (its bookcase) and "where they go", and the Collection
 * search. Kept for this browser tab (sessionStorage, so a refresh keeps it too) and cleared when
 * you log out.
 */
export interface PageMemory {
  term: string;
  added: InventoryItem[];
  location: string;
  shelfSearch: string;
}

const KEY = "neverdisc_pages";
const EMPTY: PageMemory = { term: "", added: [], location: "", shelfSearch: "" };
const listeners = new Set<() => void>();
let state: PageMemory = load();

function load(): PageMemory {
  try {
    const saved = sessionStorage.getItem(KEY);
    if (saved) return { ...EMPTY, ...(JSON.parse(saved) as Partial<PageMemory>) };
  } catch {
    // Storage blocked or unreadable: start fresh.
  }
  return EMPTY;
}

function changed(): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(state));
  } catch {
    // Storage blocked: it's still remembered until the page reloads.
  }
  listeners.forEach((listener) => listener());
}

export function remember(
  change: Partial<PageMemory> | ((current: PageMemory) => Partial<PageMemory>),
): void {
  state = { ...state, ...(typeof change === "function" ? change(state) : change) };
  changed();
}

export function forgetPages(): void {
  state = EMPTY;
  changed();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function usePageMemory(): PageMemory {
  return useSyncExternalStore(subscribe, () => state);
}

/** A title's own page. */
export function titlePath(title: { media_type: string; tmdb_id: number }): string {
  return `/dashboard/title/${title.media_type}/${title.tmdb_id}`;
}
