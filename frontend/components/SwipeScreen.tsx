"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { ApiError, getDeck, getFilmDetail, postSwipe } from "@/lib/api";
import {
  loadIdentity,
  loadProgress,
  saveIdentity,
  saveProgress,
  type Identity,
} from "@/lib/session";
import type { DeckFilm, FilmDetail, SwipeDecision } from "@/lib/types";
import { SwipeCard } from "@/components/SwipeCard";
import { FilmDetailSheet } from "@/components/FilmDetailSheet";
import { PosterImage } from "@/components/PosterImage";
import { posterUrl } from "@/lib/tmdb";

/* How many upcoming films to prefetch detail for (SPEC section 5: 3 ahead). */
const PREFETCH_AHEAD = 3;

/* The deck is revealed in chunks: swipe this many, then a "Load more" button
   unlocks the next batch (already downloaded, so no network). Purely a pacing
   choice so a large deck doesn't feel endless. */
const REVEAL_CHUNK = 45;

export function SwipeScreen() {
  const params = useParams<{ sessionId: string }>();
  const search = useSearchParams();
  const sessionId = Number(params.sessionId);

  /* Resolve identity during render (no effect needed): the partner's identity is
     in the share link's query, the host's is in storage. Derived, not stored in
     state, so it can't trigger a cascading re-render. Computed before the state
     below because the starting card index is read from this user's saved
     progress. */
  const identity = useMemo<Identity | null>(() => {
    const u = search.get("u");
    if (u) {
      return {
        sessionId,
        userId: Number(u),
        name: search.get("name") ?? "You",
        partnerName: search.get("from") ?? "your partner",
      };
    }
    const stored = loadIdentity();
    return stored && stored.sessionId === sessionId ? stored : null;
  }, [sessionId, search]);

  const [films, setFilms] = useState<DeckFilm[] | null>(null);
  // Resume at the card this phone last left off on (saved per session + user),
  // so returning from the matches screen doesn't restart at the first film.
  const [index, setIndex] = useState(() =>
    loadProgress(sessionId, identity?.userId ?? null),
  );
  // How many cards are currently unlocked. Rounds up to the chunk that contains
  // the resumed index, so coming back mid-deck keeps the same "Load more" rhythm
  // (and re-shows the button if you left off exactly at a boundary).
  const [visibleCount, setVisibleCount] = useState(() => {
    const start = loadProgress(sessionId, identity?.userId ?? null);
    return Math.max(REVEAL_CHUNK, Math.ceil(start / REVEAL_CHUNK) * REVEAL_CHUNK);
  });
  const [error, setError] = useState<string | null>(null);

  // Lazy film detail (runtime + keywords), cached by tmdb_id as we prefetch.
  const [details, setDetails] = useState<Map<number, FilmDetail>>(new Map());

  // Button-driven exits for the top card: bump nonce to trigger a fly-out.
  const [trigger, setTrigger] = useState<{
    decision: SwipeDecision;
    nonce: number;
  } | null>(null);
  const pending = useRef(false);

  // Celebration overlay for a fresh match.
  const [matchFilm, setMatchFilm] = useState<DeckFilm | null>(null);

  // The film whose detail sheet is open (null = closed).
  const [detailFilm, setDetailFilm] = useState<DeckFilm | null>(null);

  // tmdb_ids we've already started a detail fetch for, so the prefetch effect
  // doesn't depend on (and re-run with) the details map as entries arrive.
  const requested = useRef<Set<number>>(new Set());

  /* Persist a link-derived identity so a later refresh (with no query) still
     knows who this phone is. Writing to storage is a side effect, so it belongs
     in an effect rather than in the memo above. */
  useEffect(() => {
    if (identity) saveIdentity(identity);
  }, [identity]);


  /* Remember how far through the deck this phone is. Writing on every index
     change means a trip to the matches screen and back resumes at the same
     card. */
  useEffect(() => {
    if (identity) saveProgress(sessionId, identity.userId, index);
  }, [identity, sessionId, index]);

  /* Load the frozen deck for this session, then snap to the furthest card this
     phone has reached. The index/visibleCount state initialise from saved
     progress, but if identity wasn't resolved on first render they default to 0;
     doing the snap here (once the deck lands, identity known) corrects that so a
     brief load can't strand you back on already-swiped cards. saveProgress is
     one-way, so the stored value is always the furthest card reached. */
  useEffect(() => {
    if (!identity) return;
    getDeck(sessionId)
      .then((res) => {
        setFilms(res.deck);
        const saved = loadProgress(sessionId, identity.userId);
        if (saved > 0) {
          setIndex((i) => Math.max(i, saved));
          setVisibleCount((v) =>
            Math.max(v, Math.ceil(saved / REVEAL_CHUNK) * REVEAL_CHUNK),
          );
        }
      })
      .catch((err) =>
        setError(
          err instanceof ApiError ? err.message : "Could not load the deck.",
        ),
      );
  }, [identity, sessionId]);

  /* Prefetch detail for the next few films so taps feel instant and we honour
     the spec's "prefetch 3 ahead" rule. A missing film (404) is ignored; detail
     is enrichment, not required to show the card. */
  useEffect(() => {
    if (!films) return;
    const upcoming = films.slice(index, index + PREFETCH_AHEAD);
    for (const film of upcoming) {
      if (requested.current.has(film.tmdb_id)) continue;
      requested.current.add(film.tmdb_id);
      getFilmDetail(sessionId, film.tmdb_id)
        .then((detail) =>
          setDetails((prev) => new Map(prev).set(film.tmdb_id, detail)),
        )
        .catch(() => {
          /* ignore: film has no detail / TMDB 404. Drop it from `requested` so
             a later pass may retry. */
          requested.current.delete(film.tmdb_id);
        });
    }
  }, [films, index, sessionId]);

  /* Warm the next few posters in the browser's image cache so a card's artwork
     is already downloaded by the time it reaches the top. Without this, a fast
     swipe shows a blank card for a second while the w500 poster loads. */
  useEffect(() => {
    if (!films) return;
    for (const film of films.slice(index, index + PREFETCH_AHEAD + 1)) {
      const url = posterUrl(film.poster_path, "w500");
      if (url) {
        const img = new Image();
        img.src = url; // fire-and-forget: browser caches it for the real <img>
      }
    }
  }, [films, index]);

  const recordDecision = useCallback(
    async (film: DeckFilm, decision: SwipeDecision) => {
      if (!identity) return;
      try {
        const result = await postSwipe(
          sessionId,
          identity.userId,
          film.tmdb_id,
          decision,
        );
        if (result.matched) setMatchFilm(film);
      } catch {
        // Non-blocking: swipes are append-only, so a missed one can be redone.
        setError("That swipe didn't save. Check your connection.");
      }
    },
    [identity, sessionId],
  );

  /* The single place a decision lands (from drag OR buttons). The card has
     already flown out by now, so we advance and fire the API optimistically. */
  const handleDecision = useCallback(
    (film: DeckFilm, decision: SwipeDecision) => {
      pending.current = false;
      setTrigger(null);
      setIndex((i) => i + 1);
      void recordDecision(film, decision);
    },
    [recordDecision],
  );

  function pressButton(decision: SwipeDecision) {
    if (pending.current) return; // ignore taps mid-animation
    pending.current = true;
    setTrigger({ decision, nonce: Date.now() });
  }

  // `cap` is the last unlocked card (visibleCount, clamped to the real deck).
  // Once the deck has loaded there are three outcomes: show the card at `index`,
  // offer "Load more" at a chunk boundary, or the deck is genuinely finished.
  const cap = films ? Math.min(visibleCount, films.length) : 0;
  const top = films && index < cap ? films[index] : null;
  const peek = films && index + 1 < cap ? films[index + 1] : null;
  const atGate = films !== null && index >= cap && index < films.length;
  const exhausted = films !== null && index >= films.length;

  function revealMore() {
    setVisibleCount((v) => v + REVEAL_CHUNK);
  }

  const progressLabel = films
    ? films.length === 0
      ? "No films"
      : `${Math.min(index + 1, cap)} / ${cap}`
    : "";

  /* ---- States ------------------------------------------------------------ */
  if (!identity) {
    return (
      <Centered>
        <p className="text-center text-ink-soft">
          Open your personal link to join this session.
        </p>
        <Link href="/new" className="font-bold text-rose underline">
          Back to setup
        </Link>
      </Centered>
    );
  }

  if (error && !films) {
    return (
      <Centered>
        <p className="text-center text-rose-deep">{error}</p>
        <Link href="/new" className="font-bold text-rose underline">
          Back to setup
        </Link>
      </Centered>
    );
  }

  if (!films) {
    return <Centered>Loading your deck…</Centered>;
  }

  if (films.length === 0) {
    return (
      <Centered>
        <p className="text-center text-ink-soft">
          No films matched those filters. Try broadening your languages or genres.
        </p>
        <Link href="/new" className="font-bold text-rose underline">
          Change filters
        </Link>
      </Centered>
    );
  }

  const matchesHref = `/s/${sessionId}/matches?u=${identity.userId}`;

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col px-4 pt-3">
      {/* Top bar: who you are + progress + a shortcut to matches. */}
      <header className="flex items-center justify-between px-1 pb-3">
        <span className="text-sm font-bold text-ink">
          {identity.name}
          <span className="font-normal text-ink-soft"> & {identity.partnerName}</span>
        </span>
        <span className="text-sm font-semibold text-ink-soft">{progressLabel}</span>
        <Link
          href={matchesHref}
          className="rounded-full bg-surface/80 px-3 py-1 text-sm font-bold text-rose-deep shadow-sm"
        >
          Matches ♥
        </Link>
      </header>

      {top ? (
        /* Grow to fill the space under the header and centre the card + buttons
           vertically, so the deck doesn't cling to the top of the screen. */
        <div className="flex flex-1 flex-col justify-center gap-2 pb-4">
          {/* Card area, locked to a poster's 2:3 aspect ratio. */}
          <div className="relative mx-auto aspect-[2/3] w-full">
            {peek && (
              <div className="absolute inset-0 -z-0 scale-[0.94] translate-y-3 opacity-90">
                <SwipeCard
                  key={peek.tmdb_id}
                  film={peek}
                  detail={details.get(peek.tmdb_id)}
                  interactive={false}
                  trigger={null}
                  onDecision={() => {}}
                />
              </div>
            )}
            <SwipeCard
              key={top.tmdb_id}
              film={top}
              detail={details.get(top.tmdb_id)}
              interactive
              trigger={trigger}
              onDecision={(decision) => handleDecision(top, decision)}
              onOpenDetail={() => setDetailFilm(top)}
            />
          </div>

          {/* Big thumb-friendly buttons mirror the swipe gestures. */}
          <div className="flex items-center justify-center gap-8 pt-6">
            <button
              type="button"
              aria-label="Pass"
              onClick={() => pressButton("pass")}
              className="flex h-16 w-16 items-center justify-center rounded-full border-2 border-pass bg-surface text-3xl text-pass shadow-md active:scale-90"
            >
              ✕
            </button>
            <button
              type="button"
              aria-label="Like"
              onClick={() => pressButton("like")}
              className="flex h-20 w-20 items-center justify-center rounded-full bg-rose text-4xl text-white shadow-lg shadow-rose/40 active:scale-90"
            >
              ♥
            </button>
          </div>
        </div>
      ) : atGate ? (
        /* Chunk boundary: reveal the next batch (already downloaded). */
        <Centered>
          <div className="text-5xl">🎬</div>
          <p className="text-center text-xl font-extrabold">{cap} films so far</p>
          <p className="text-center text-ink-soft">
            Not feeling these? Keep going, or check your matches.
          </p>
          <button
            type="button"
            onClick={revealMore}
            className="rounded-full bg-rose px-8 py-4 text-lg font-extrabold text-white shadow-lg shadow-rose/30 active:scale-95"
          >
            Load {Math.min(REVEAL_CHUNK, films.length - cap)} more
          </button>
          <Link href={matchesHref} className="text-sm font-semibold text-ink-soft underline">
            See our matches ♥
          </Link>
        </Centered>
      ) : exhausted ? (
        /* Deck exhausted. */
        <Centered>
          <div className="text-5xl">🍿</div>
          <p className="text-center text-xl font-extrabold">
            That&apos;s the whole deck!
          </p>
          <p className="text-center text-ink-soft">
            See the films you and {identity.partnerName} both liked.
          </p>
          <Link
            href={matchesHref}
            className="rounded-full bg-rose px-8 py-4 text-lg font-extrabold text-white shadow-lg shadow-rose/30 active:scale-95"
          >
            See our matches ♥
          </Link>
          {/* Escape hatch: a short/empty deck shouldn't trap you here with no
              way to try different filters. */}
          <Link href="/new" className="text-sm font-semibold text-ink-soft underline">
            Start a new pick with different filters
          </Link>
        </Centered>
      ) : null}

      {error && top && (
        <p className="pb-2 text-center text-xs text-rose-deep">{error}</p>
      )}

      {/* Tap-to-open film detail sheet. */}
      <AnimatePresence>
        {detailFilm && (
          <FilmDetailSheet
            film={detailFilm}
            detail={details.get(detailFilm.tmdb_id)}
            onClose={() => setDetailFilm(null)}
          />
        )}
      </AnimatePresence>

      {/* Match celebration. */}
      <AnimatePresence>
        {matchFilm && (
          <motion.div
            className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-5 bg-black/60 px-8 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setMatchFilm(null)}
          >
            <motion.div
              initial={{ scale: 0.6, rotate: -6 }}
              animate={{ scale: 1, rotate: 0 }}
              transition={{ type: "spring", stiffness: 260, damping: 18 }}
              className="flex flex-col items-center gap-4"
            >
              <p className="text-4xl font-black text-white drop-shadow">
                It&apos;s a match! 🎉
              </p>
              <div className="h-56 w-40 overflow-hidden rounded-2xl shadow-2xl">
                <PosterImage
                  posterPath={matchFilm.poster_path}
                  title={matchFilm.title}
                  size="w342"
                  className="h-full w-full"
                />
              </div>
              <p className="text-center text-lg font-bold text-white">
                You both liked {matchFilm.title}
              </p>
              <p className="text-sm text-white/70">tap to keep swiping</p>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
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
