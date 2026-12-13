/*
 * TMDB image helpers. The backend stores only TMDB's relative `poster_path`
 * (e.g. "/abc.jpg"); the full image lives on TMDB's CDN. We build the URL here
 * so no component hardcodes the CDN host or a size.
 */

const IMAGE_BASE = "https://image.tmdb.org/t/p";

/* `size` is a TMDB bucket: w342 (list thumbs), w500 (cards), w780 (detail). */
export function posterUrl(
  posterPath: string | null,
  size: "w342" | "w500" | "w780" = "w500",
): string | null {
  if (!posterPath) return null;
  return `${IMAGE_BASE}/${size}${posterPath}`;
}

/* "2024" from "2024-03-01", or "" when the backend has no release date. */
export function releaseYear(releaseDate: string | null): string {
  if (!releaseDate) return "";
  return releaseDate.slice(0, 4);
}

/* "2h 46m" from a TMDB runtime in minutes; "" when unknown. */
export function formatRuntime(runtime: number | null): string {
  if (!runtime || runtime <= 0) return "";
  const hours = Math.floor(runtime / 60);
  const minutes = runtime % 60;
  if (hours === 0) return `${minutes}m`;
  return minutes === 0 ? `${hours}h` : `${hours}h ${minutes}m`;
}
