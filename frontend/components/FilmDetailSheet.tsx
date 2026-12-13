"use client";

import { motion } from "motion/react";
import type { DeckFilm, FilmDetail } from "@/lib/types";
import { PosterImage } from "@/components/PosterImage";
import { formatRuntime, releaseYear } from "@/lib/tmdb";

/*
 * Bottom sheet with a film's full write-up. Opened by tapping a card.
 *
 * It shows everything the deck already carries (title, overview, rating, year,
 * language) plus the lazily-fetched detail (runtime, all keywords, and a trailer
 * link once the backend returns one). `detail` may be undefined if the prefetch
 * hasn't landed yet, so every detail-only field is guarded.
 */
export function FilmDetailSheet({
  film,
  detail,
  onClose,
}: {
  film: DeckFilm;
  detail?: FilmDetail;
  onClose: () => void;
}) {
  const year = releaseYear(film.release_date);
  const runtime = formatRuntime(detail?.runtime ?? null);
  const trailerUrl = detail?.trailer_key
    ? `https://www.youtube.com/watch?v=${detail.trailer_key}`
    : null;

  return (
    // Full-screen dimmer; a tap on the backdrop closes the sheet.
    <motion.div
      className="fixed inset-0 z-40 flex items-end justify-center bg-black/50"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
    >
      {/* The sheet. stopPropagation so taps inside don't bubble to the dimmer. */}
      <motion.div
        className="max-h-[85vh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-cream px-5 pb-8 pt-3"
        initial={{ y: "100%" }}
        animate={{ y: 0 }}
        exit={{ y: "100%" }}
        transition={{ type: "spring", stiffness: 320, damping: 34 }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Grab handle. */}
        <div className="mx-auto mb-4 h-1.5 w-12 rounded-full bg-ink/15" />

        <div className="flex gap-4">
          <div className="h-36 w-24 shrink-0 overflow-hidden rounded-xl shadow-md">
            <PosterImage
              posterPath={film.poster_path}
              title={film.title}
              size="w342"
              className="h-full w-full"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <h2 className="text-xl font-extrabold leading-tight text-ink">
              {film.title}
            </h2>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-medium text-ink-soft">
              {year && <span>{year}</span>}
              {runtime && <span>· {runtime}</span>}
              <span>· {film.original_language.toUpperCase()}</span>
            </div>
            <span className="w-fit rounded-full bg-gold/20 px-2.5 py-0.5 text-sm font-bold text-ink">
              ★ {film.vote_average.toFixed(1)}
              <span className="font-normal text-ink-soft">
                {" "}
                ({film.vote_count.toLocaleString()})
              </span>
            </span>
          </div>
        </div>

        {trailerUrl && (
          <a
            href={trailerUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 flex items-center justify-center gap-2 rounded-full bg-rose px-5 py-3 text-base font-extrabold text-white shadow-md shadow-rose/30 active:scale-95"
          >
            ▶ Watch trailer
          </a>
        )}

        {film.overview && (
          <p className="mt-4 text-[15px] leading-relaxed text-ink">
            {film.overview}
          </p>
        )}

        {detail?.keywords && detail.keywords.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {detail.keywords.map((kw) => (
              <span
                key={kw}
                className="rounded-full bg-surface px-3 py-1 text-xs font-medium text-ink-soft shadow-sm"
              >
                {kw}
              </span>
            ))}
          </div>
        )}

        <button
          type="button"
          onClick={onClose}
          className="mt-6 w-full rounded-full border-2 border-pass/50 py-3 text-base font-bold text-ink-soft active:scale-95"
        >
          Close
        </button>
      </motion.div>
    </motion.div>
  );
}
