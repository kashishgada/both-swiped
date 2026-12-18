"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { ApiError, getMatches, markWatched } from "@/lib/api";
import { loadIdentity, type Identity } from "@/lib/session";
import type { MatchFilm } from "@/lib/types";
import { PosterImage } from "@/components/PosterImage";
import { releaseYear } from "@/lib/tmdb";

/* Re-fetch matches on this cadence. There are no websockets (out of scope), so
   a gentle poll is how one phone sees the match the other phone just completed. */
const POLL_MS = 4000;

export function MatchesScreen() {
  const params = useParams<{ sessionId: string }>();
  const search = useSearchParams();
  const sessionId = Number(params.sessionId);

  const [matches, setMatches] = useState<MatchFilm[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  /* Identity derived during render (no effect): prefer the stored identity,
     which has the real names, and fall back to the link's ?u= for a cold open. */
  const identity = useMemo<Identity | null>(() => {
    const stored = loadIdentity();
    if (stored && stored.sessionId === sessionId) return stored;
    const u = search.get("u");
    if (u) {
      return {
        sessionId,
        userId: Number(u),
        name: search.get("name") ?? "You",
        partnerName: search.get("from") ?? "your partner",
      };
    }
    return null;
  }, [sessionId, search]);

  const refresh = useCallback(async () => {
    try {
      const res = await getMatches(sessionId);
      setMatches(res.matches);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load matches.");
    }
  }, [sessionId]);

  /* Poll while the screen is open. This effect legitimately subscribes to an
     external system (the API): the initial fetch + interval is the subscription,
     and refresh() only sets state after its await, not synchronously. */
  useEffect(() => {
    if (!identity) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- async poll, see above
    void refresh();
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, [identity, refresh]);

  async function toggleWatched(film: MatchFilm) {
    if (film.watched) return; // one-way: the backend has no un-watch endpoint
    // Optimistic: flip locally, then persist.
    setMatches((prev) =>
      prev
        ? prev.map((m) =>
            m.tmdb_id === film.tmdb_id ? { ...m, watched: true } : m,
          )
        : prev,
    );
    try {
      await markWatched(sessionId, film.tmdb_id);
    } catch {
      void refresh(); // revert to server truth if it failed
    }
  }

  if (!identity) {
    return (
      <Centered>
        <p className="text-center text-ink-soft">
          Open your personal link to view this session.
        </p>
        <Link href="/new" className="font-bold text-rose underline">
          Back to setup
        </Link>
      </Centered>
    );
  }

  if (error && !matches) {
    return (
      <Centered>
        <p className="text-center text-rose-deep">{error}</p>
        <Link href="/new" className="font-bold text-rose underline">
          Back to setup
        </Link>
      </Centered>
    );
  }

  if (!matches) {
    return <Centered>Loading matches…</Centered>;
  }

  const swipeHref = `/s/${sessionId}/swipe?u=${identity.userId}`;

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col px-4 pt-3">
      <header className="flex items-center justify-between px-1 pb-4">
        <div>
          <h1 className="text-xl font-extrabold">You both liked</h1>
          <p className="text-sm text-ink-soft">
            {matches.length === 0
              ? "nothing yet"
              : `${matches.length} film${matches.length === 1 ? "" : "s"}`}
          </p>
        </div>
        <Link
          href={swipeHref}
          className="rounded-full bg-surface/80 px-3 py-1 text-sm font-bold text-rose-deep shadow-sm"
        >
          ← Keep swiping
        </Link>
      </header>

      {matches.length === 0 ? (
        <Centered>
          <div className="text-5xl">🎬</div>
          <p className="text-center text-ink-soft">
            No matches yet. When you and {identity.partnerName} both like the same
            film, it lands here.
          </p>
          <Link href={swipeHref} className="font-bold text-rose underline">
            Keep swiping
          </Link>
          {/* Escape hatch: if the deck is finished with no matches, "keep
              swiping" just loops back here, so offer a way to start over. */}
          <Link href="/new" className="text-sm font-semibold text-ink-soft underline">
            Start a new pick with different filters
          </Link>
        </Centered>
      ) : (
        <ul className="flex flex-col gap-3 pb-6">
          <AnimatePresence initial={false}>
            {matches.map((film) => (
              <motion.li
                key={film.tmdb_id}
                layout
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.9 }}
                className="flex gap-3 overflow-hidden rounded-2xl bg-surface/85 p-3 shadow-sm"
              >
                <div className="h-28 w-20 shrink-0 overflow-hidden rounded-xl">
                  <PosterImage
                    posterPath={film.poster_path}
                    title={film.title}
                    size="w342"
                    className="h-full w-full"
                  />
                </div>
                <div className="flex min-w-0 flex-1 flex-col">
                  <h2 className="truncate text-lg font-bold">{film.title}</h2>
                  <p className="text-sm text-ink-soft">
                    {releaseYear(film.release_date)} · ★{" "}
                    {film.vote_average.toFixed(1)} ·{" "}
                    {film.original_language.toUpperCase()}
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs text-ink-soft/90">
                    {film.overview}
                  </p>
                  <div className="mt-auto pt-2">
                    <button
                      type="button"
                      onClick={() => toggleWatched(film)}
                      disabled={film.watched}
                      className={
                        "rounded-full px-4 py-1.5 text-sm font-bold transition active:scale-95 " +
                        (film.watched
                          ? "bg-gold/20 text-ink"
                          : "bg-rose text-white shadow-sm shadow-rose/30")
                      }
                    >
                      {film.watched ? "Watched ✓" : "Mark watched"}
                    </button>
                  </div>
                </div>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </main>
  );
}

function Centered({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center gap-4 px-8">
      {children}
    </main>
  );
}
