import { useEffect, useState, useSyncExternalStore } from "react";
import type { AnchorHTMLAttributes, MouseEvent } from "react";

/*
  A very small router: the app only has a handful of pages, so this avoids a dependency.
  In production the backend serves index.html for unknown paths, so deep links and refreshes work.
*/

const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("popstate", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("popstate", listener);
  };
}

/** Where you land after logging in: the Explore page, for adding discs. */
export const HOME_TAB = "/dashboard/explore";

export function navigate(to: string, { replace = false } = {}): void {
  if (to === window.location.pathname + window.location.search) return;
  if (replace) window.history.replaceState(null, "", to);
  else window.history.pushState(null, "", to);
  listeners.forEach((listener) => listener());
  window.scrollTo(0, 0);
}

export function usePath(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname);
}

type LinkProps = AnchorHTMLAttributes<HTMLAnchorElement> & { to: string };

/** An ordinary link that changes page without a reload. Ctrl/middle-click still open a new tab. */
export function Link({ to, onClick, ...props }: LinkProps) {
  function handleClick(event: MouseEvent<HTMLAnchorElement>) {
    onClick?.(event);
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    navigate(to);
  }
  return <a href={to} onClick={handleClick} {...props} />;
}

// The page a title or disc page was opened from (set by the link that opened it).
let openedFrom: string | null = null;

/** Call from a link that opens a detail page, so that page's Back returns to the same spot. */
export function rememberOpenedFrom(): void {
  openedFrom = window.location.pathname;
}

/**
 * "Back" for a detail page: the browser's back (same scroll position, same search) when it was
 * opened from `listPage`, otherwise straight to `listPage` (e.g. opened from a bookmark).
 */
export function useBack(listPage: string): () => void {
  const [from] = useState(() => openedFrom);
  useEffect(() => {
    openedFrom = null;
  }, []);
  return () => (from === listPage ? window.history.back() : navigate(listPage));
}

export function Redirect({ to }: { to: string }) {
  useEffect(() => navigate(to, { replace: true }), [to]);
  return null;
}
