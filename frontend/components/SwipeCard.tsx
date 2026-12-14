"use client";

import { useEffect, useRef } from "react";
import { animate, motion, useMotionValue, useTransform } from "motion/react";
import type { DeckFilm, FilmDetail, SwipeDecision } from "@/lib/types";
import { PosterImage } from "@/components/PosterImage";
import { formatRuntime, releaseYear } from "@/lib/tmdb";

/*
 * One swipeable film card.
 *
 * The card owns ALL of its exits so a decision is only ever reported once:
 *  - a drag released past the threshold flies the card out, then reports it;
 *  - a tap on the parent's ✕ / ♥ buttons sets `trigger`, which flies it the
 *    same way. Both funnel through exitTo(), so there is a single code path.
 *
 * SWIPE_COMMIT_PX / SWIPE_COMMIT_VELOCITY are the feel of the gesture: how far
 * or how fast a drag must go to count. They are the most worth tuning by hand.
 */
const SWIPE_COMMIT_PX = 110;
const SWIPE_COMMIT_VELOCITY = 500;
const FLY_OUT_PX = 600; // how far off-screen the card animates on exit

export function SwipeCard({
  film,
  detail,
  interactive,
  trigger,
  onDecision,
  onOpenDetail,
}: {
  film: DeckFilm;
  detail?: FilmDetail;
  interactive: boolean;
  /* Bumped by the parent's buttons to fly the card without a drag. */
  trigger: { decision: SwipeDecision; nonce: number } | null;
  onDecision: (decision: SwipeDecision) => void;
  /* A tap (not a drag) on the card opens the full detail sheet. */
  onOpenDetail?: () => void;
}) {
  const x = useMotionValue(0);
  // Tie rotation and the LIKE/PASS stamps to horizontal drag distance.
  const rotate = useTransform(x, [-FLY_OUT_PX, 0, FLY_OUT_PX], [-18, 0, 18]);
  const likeOpacity = useTransform(x, [20, 120], [0, 1]);
  const passOpacity = useTransform(x, [-120, -20], [1, 0]);

  // Suppress the "open details" click that can trail a drag. A swipe may still
  // emit a click on release, so we record when a drag last happened and ignore
  // any click within a moment of it — only a genuine tap opens the sheet.
  const draggedAt = useRef(0);

  function exitTo(decision: SwipeDecision) {
    const target = decision === "like" ? FLY_OUT_PX : -FLY_OUT_PX;
    // A fixed-duration tween, not a spring: the card leaves on a predictable
    // schedule and onComplete (which unmounts it) fires right after. A spring
    // only "completes" once it settles, which left the card lingering off-screen.
    animate(x, target, {
      type: "tween",
      duration: 0.28,
      ease: "easeIn",
      onComplete: () => onDecision(decision),
    });
  }

  // Parent buttons: when `trigger` changes (new nonce), fly accordingly.
  useEffect(() => {
    if (trigger) exitTo(trigger.decision);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trigger?.nonce]);

  const year = releaseYear(film.release_date);
  const runtime = formatRuntime(detail?.runtime ?? null);

  return (
    <motion.div
      className="absolute inset-0 touch-none select-none overflow-hidden rounded-3xl bg-surface shadow-xl shadow-rose/20"
      style={{ x, rotate }}
      drag={interactive ? "x" : false}
      dragSnapToOrigin
      dragElastic={0.6}
      onDragStart={() => {
        draggedAt.current = Date.now();
      }}
      onDragEnd={(_, info) => {
        draggedAt.current = Date.now(); // so the trailing click is ignored below
        const past = Math.abs(info.offset.x) > SWIPE_COMMIT_PX;
        const fast = Math.abs(info.velocity.x) > SWIPE_COMMIT_VELOCITY;
        if (past || fast) exitTo(info.offset.x > 0 ? "like" : "pass");
        // Otherwise dragSnapToOrigin springs the card back to center.
      }}
      // Open details on a genuine tap. We open on click (so there is no second,
      // trailing click to immediately dismiss the sheet) and skip it when a drag
      // just happened.
      onClick={() => {
        if (!interactive) return;
        if (Date.now() - draggedAt.current < 250) return;
        onOpenDetail?.();
      }}
    >
      <PosterImage
        posterPath={film.poster_path}
        title={film.title}
        size="w500"
        className="h-full w-full"
      />

      {/* Darkening gradient so white text stays readable over any poster. */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-2/3 bg-gradient-to-t from-black/85 via-black/40 to-transparent" />

      {/* LIKE / PASS stamps that fade in with the drag. */}
      <motion.div
        style={{ opacity: likeOpacity }}
        className="pointer-events-none absolute left-5 top-6 rotate-[-12deg] rounded-xl border-4 border-rose px-4 py-1 text-3xl font-black tracking-wider text-rose"
      >
        LIKE
      </motion.div>
      <motion.div
        style={{ opacity: passOpacity }}
        className="pointer-events-none absolute right-5 top-6 rotate-[12deg] rounded-xl border-4 border-pass px-4 py-1 text-3xl font-black tracking-wider text-pass"
      >
        PASS
      </motion.div>

      {/* Film info. */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 flex flex-col gap-2 p-5 text-white">
        <div className="flex items-end justify-between gap-3">
          <h2 className="text-2xl font-extrabold leading-tight drop-shadow">
            {film.title}
          </h2>
          <span className="shrink-0 rounded-full bg-white/20 px-2.5 py-1 text-sm font-bold">
            ★ {film.vote_average.toFixed(1)}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm font-medium text-white/80">
          {year && <span>{year}</span>}
          {runtime && <span>· {runtime}</span>}
          <span>· {film.original_language.toUpperCase()}</span>
        </div>
        {film.overview && (
          <p className="line-clamp-2 text-sm leading-snug text-white/85">
            {film.overview}
          </p>
        )}
        {detail?.keywords && detail.keywords.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {detail.keywords.slice(0, 3).map((kw) => (
              <span
                key={kw.id}
                className="rounded-full bg-white/20 px-2 py-0.5 text-xs"
              >
                {kw.name}
              </span>
            ))}
          </div>
        )}
        {/* Affordance: the card is tappable for the full write-up + trailer. */}
        <span className="pt-1 text-xs font-semibold uppercase tracking-wide text-white/60">
          Tap for details
        </span>
      </div>
    </motion.div>
  );
}
