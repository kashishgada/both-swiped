"use client";

import { useEffect, useState } from "react";
import { motion } from "motion/react";
import type { DeckFilm, FilmDetail, KeywordFilm, KeywordOption } from "@/lib/types";
import { getKeywordFilms } from "@/lib/api";
import { PosterImage } from "@/components/PosterImage";
import { formatRuntime, releaseYear } from "@/lib/tmdb";

/*
 * Bottom sheet with a film's full write-up. Opened by tapping a card.
 *
 * It shows everything the deck already carries (title, overview, rating, year,
 * language) plus the lazily-fetched detail (runtime, all keywords, and a trailer
 * link once the backend returns one). `detail` may be undefined if the prefetch
 * hasn't landed yet, so every detail-only field is guarded.
 *
 * Tapping a keyword opens a non-destructive "browse" view listing films that
 * share that keyword (#4): it swaps the sheet's contents and a back arrow
 * returns to the write-up, so the user's place in the deck is never touched.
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

  // Which keyword the user is browsing, plus that fetch's films and status.
  const [browse, setBrowse] = useState<KeywordOption | null>(null);
  const [films, setFilms] = useState<KeywordFilm[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  // The effect only fetches and updates state in async callbacks; the "loading"
  // reset happens in openBrowse (an event handler) so nothing sets state
  // synchronously inside the effect.
  useEffect(() => {
    if (!browse) return;
    let cancelled = false; // ignore a resolved fetch after the user backs out
    getKeywordFilms(browse.id)
      .then((results) => {
        if (!cancelled) {
          setFilms(results);
          setStatus("ready");
        }
      })
      .catch(() => {
        if (!cancelled) setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [browse]);

  function openBrowse(kw: KeywordOption) {
    setStatus("loading");
    setFilms([]);
    setBrowse(kw);
  }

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

        {browse ? (
          <BrowseByKeyword
            keyword={browse}
            films={films}
            status={status}
            onBack={() => setBrowse(null)}
          />
        ) : (
          <>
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
                  <button
                    key={kw.id}
                    type="button"
                    onClick={() => openBrowse(kw)}
                    className="rounded-full bg-surface px-3 py-1 text-xs font-medium text-ink-soft shadow-sm active:scale-95"
                  >
                    {kw.name}
                  </button>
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
          </>
        )}
      </motion.div>
    </motion.div>
  );
}

/* The non-destructive keyword browse list. Purely a lookup: nothing here swipes
   or changes the deck, so a back tap returns the user exactly where they were. */
function BrowseByKeyword({
  keyword,
  films,
  status,
  onBack,
}: {
  keyword: KeywordOption;
  films: KeywordFilm[];
  status: "loading" | "ready" | "error";
  onBack: () => void;
}) {
  return (
    <>
      <div className="mb-3 flex items-center gap-3">
        <button
          type="button"
          onClick={onBack}
          className="rounded-full px-2 py-1 text-lg font-bold text-ink-soft active:scale-95"
          aria-label="Back to film"
        >
          ←
        </button>
        <h2 className="text-lg font-extrabold text-ink">
          More like <span className="text-rose">{keyword.name}</span>
        </h2>
      </div>

      {status === "loading" && (
        <p className="py-8 text-center text-sm text-ink-soft">Loading…</p>
      )}
      {status === "error" && (
        <p className="py-8 text-center text-sm text-ink-soft">
          Couldn&apos;t load related films. Tap back and try again.
        </p>
      )}
      {status === "ready" && films.length === 0 && (
        <p className="py-8 text-center text-sm text-ink-soft">
          No other films tagged with this.
        </p>
      )}

      {status === "ready" && films.length > 0 && (
        <ul className="flex flex-col gap-3">
          {films.map((f) => (
            <li key={f.tmdb_id} className="flex gap-3">
              <div className="h-24 w-16 shrink-0 overflow-hidden rounded-lg shadow-sm">
                <PosterImage
                  posterPath={f.poster_path}
                  title={f.title}
                  size="w342"
                  className="h-full w-full"
                />
              </div>
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="truncate font-bold text-ink">{f.title}</span>
                <span className="text-xs font-medium text-ink-soft">
                  {releaseYear(f.release_date) || "—"} · ★{" "}
                  {f.vote_average.toFixed(1)}
                </span>
                {f.overview && (
                  <span className="line-clamp-2 text-xs leading-snug text-ink-soft">
                    {f.overview}
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
