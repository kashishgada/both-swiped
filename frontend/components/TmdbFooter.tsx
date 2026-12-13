/*
 * TMDB attribution. SPEC section 5 makes this exact wording a requirement, not a
 * nicety, so it appears on every screen via the root layout.
 */
export function TmdbFooter() {
  return (
    <footer className="px-6 py-4 text-center text-[11px] leading-snug text-ink-soft/70">
      This product uses the TMDB API but is not endorsed or certified by TMDB.
    </footer>
  );
}
