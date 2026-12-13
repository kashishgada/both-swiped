"use client";

import { useState } from "react";
import { posterUrl } from "@/lib/tmdb";

/*
 * A film poster with a graceful fallback. TMDB does not have a poster for every
 * film, and an <img> to a missing path shows a broken-image icon, so when there
 * is no path (or the image fails to load) we render a soft placeholder with the
 * title instead. Plain <img> (not next/image) keeps us free of remote-host
 * config for the demo; posters come straight from TMDB's CDN.
 */
export function PosterImage({
  posterPath,
  title,
  size = "w500",
  className = "",
}: {
  posterPath: string | null;
  title: string;
  size?: "w342" | "w500" | "w780";
  className?: string;
}) {
  const [failed, setFailed] = useState(false);
  const url = posterUrl(posterPath, size);

  if (!url || failed) {
    return (
      <div
        className={`flex items-center justify-center bg-gradient-to-br from-peach/40 to-rose/30 ${className}`}
      >
        <span className="px-6 text-center text-lg font-semibold text-ink/60">
          {title}
        </span>
      </div>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={url}
      alt={`${title} poster`}
      draggable={false}
      onError={() => setFailed(true)}
      className={`object-cover ${className}`}
    />
  );
}
