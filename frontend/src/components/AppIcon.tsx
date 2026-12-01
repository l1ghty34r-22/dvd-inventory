/** The NeverDisc logo: the turquoise sparkle (the same file as the favicon). */
export function AppIcon({ size = 22 }: { size?: number }) {
  return <img className="app-icon" src="/favicon.svg" width={size} height={size} alt="" />;
}

/** A shelf with three cases standing on it (one leaning), for "Add to shelf". Uses the text colour. */
export function ShelfIcon({ size = 20 }: { size?: number }) {
  return (
    <svg
      className="shelf-icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="4" y="5" width="3.6" height="13" rx="0.8" fill="currentColor" />
      <rect x="8.8" y="7" width="3.6" height="11" rx="0.8" fill="currentColor" opacity="0.75" />
      <rect
        x="14.6"
        y="6.2"
        width="3.6"
        height="12"
        rx="0.8"
        fill="currentColor"
        transform="rotate(14 16.4 18)"
      />
      <rect x="2" y="18.6" width="20" height="2.6" rx="1" fill="currentColor" />
    </svg>
  );
}

/** The gold disc, used for the Collection tab and heading. */
export function DiscIcon({ size = 22 }: { size?: number }) {
  return <img className="app-icon" src="/disc.svg" width={size} height={size} alt="" />;
}

/** A camera, for the "photo of your shelf" button. */
export function CameraIcon() {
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
export function PlusIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 18 18" aria-hidden="true" focusable="false">
      <path d="M9 3v12M3 9h12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}
