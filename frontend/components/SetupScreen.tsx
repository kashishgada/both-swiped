"use client";

import { useEffect, useMemo, useState } from "react";
import type { Dispatch, ReactNode, SetStateAction } from "react";
import { useRouter } from "next/navigation";
import {
  ApiError,
  createOrGetUser,
  createSession,
  getGenres,
  getLanguages,
  searchKeywords,
} from "@/lib/api";
import { buildShareLink, saveIdentity } from "@/lib/session";
import type { GenreOption, KeywordOption, LanguageOption } from "@/lib/types";
import { MultiSelectChips } from "@/components/MultiSelectChips";

/*
 * The host's setup flow, in two steps on one screen:
 *   1. "form":    enter both names, pick languages + genres, create the session.
 *   2. "sharing": show the link to send to the partner, and a Start button.
 *
 * All session creation happens here (the chosen join model): the host names both
 * players, so POST /sessions has the two user ids it needs with no backend change.
 */

type Step =
  | { kind: "form" }
  | {
      kind: "sharing";
      sessionId: number;
      partnerUserId: number;
      shareLink: string;
      warning: string | null;
    };

export function SetupScreen() {
  const router = useRouter();

  // Reference data for the pickers.
  const [languages, setLanguages] = useState<LanguageOption[]>([]);
  const [genres, setGenres] = useState<GenreOption[]>([]);
  const [loadingRefs, setLoadingRefs] = useState(true);
  const [refError, setRefError] = useState<string | null>(null);

  // Form fields.
  const [hostName, setHostName] = useState("");
  const [partnerName, setPartnerName] = useState("");
  const [pickedLangs, setPickedLangs] = useState<Set<string>>(new Set(["en"]));
  const [pickedGenres, setPickedGenres] = useState<Set<number>>(new Set());
  // Keywords keep their names (not just ids) so the chips can show a label.
  const [pickedKeywords, setPickedKeywords] = useState<KeywordOption[]>([]);

  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [step, setStep] = useState<Step>({ kind: "form" });
  const [copied, setCopied] = useState(false);

  // Load languages + genres once. Genres come from TMDB (cached backend-side).
  useEffect(() => {
    Promise.all([getLanguages(), getGenres()])
      .then(([langs, gs]) => {
        setLanguages(langs);
        setGenres(gs);
      })
      .catch((err) =>
        setRefError(
          err instanceof ApiError
            ? err.message
            : "Could not reach the server. Is the backend running?",
        ),
      )
      .finally(() => setLoadingRefs(false));
  }, []);

  const canSubmit = useMemo(
    () =>
      hostName.trim().length > 0 &&
      partnerName.trim().length > 0 &&
      pickedLangs.size > 0 &&
      // Genres OR keywords: the broadened filter rule (backend enforces it too).
      (pickedGenres.size > 0 || pickedKeywords.length > 0) &&
      !submitting,
    [hostName, partnerName, pickedLangs, pickedGenres, pickedKeywords, submitting],
  );

  function toggle<Id extends string | number>(
    setState: Dispatch<SetStateAction<Set<Id>>>,
    id: Id,
  ) {
    setState((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function handleCreate() {
    setFormError(null);
    setSubmitting(true);
    try {
      // Create (or look up) both players, then the shared session + deck.
      const host = await createOrGetUser(hostName);
      const partner = await createOrGetUser(partnerName);
      if (host.id === partner.id) {
        setFormError("Both names resolve to the same person. Use two names.");
        return;
      }

      const session = await createSession(
        [host.id, partner.id],
        [...pickedLangs],
        [...pickedGenres],
        pickedKeywords.map((k) => k.id),
      );

      // Persist the host's identity so a refresh keeps them in the session.
      saveIdentity({
        sessionId: session.session_id,
        userId: host.id,
        name: host.name,
        partnerName: partner.name,
      });

      setStep({
        kind: "sharing",
        sessionId: session.session_id,
        partnerUserId: partner.id,
        shareLink: buildShareLink(
          session.session_id,
          partner.id,
          partner.name,
          host.name,
        ),
        warning: session.warning,
      });
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Something went wrong.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function copyLink(link: string) {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard blocked (e.g. non-https): the link is still visible to copy */
    }
  }

  /* ---- Sharing step ------------------------------------------------------ */
  if (step.kind === "sharing") {
    return (
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center gap-6 px-6 py-10">
        <div className="text-center">
          <div className="mb-2 text-4xl">💌</div>
          <h1 className="text-2xl font-extrabold">Send it to {partnerName}</h1>
          <p className="mt-2 text-ink-soft">
            Open this link on their phone. You both swipe the same films, and matches
            appear when you both say yes.
          </p>
        </div>

        {step.warning && (
          <p className="rounded-2xl bg-gold/15 px-4 py-3 text-center text-sm text-ink">
            {step.warning}
          </p>
        )}

        <div className="rounded-2xl bg-surface/80 p-4 shadow-sm">
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-soft">
            Shared link · Session #{step.sessionId}
          </p>
          <p className="break-all font-mono text-sm text-ink">{step.shareLink}</p>
        </div>

        <div className="flex flex-col gap-3">
          <button
            type="button"
            onClick={() => copyLink(step.shareLink)}
            className="rounded-full border border-rose/40 bg-surface px-6 py-3 font-bold text-rose-deep active:scale-95"
          >
            {copied ? "Copied! ✓" : "Copy link"}
          </button>
          <button
            type="button"
            onClick={() => router.push(`/s/${step.sessionId}/swipe`)}
            className="rounded-full bg-rose px-6 py-4 text-lg font-extrabold text-white shadow-lg shadow-rose/30 active:scale-95"
          >
            Start swiping →
          </button>
        </div>
      </main>
    );
  }

  /* ---- Form step --------------------------------------------------------- */
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-7 px-6 py-8">
      <header className="pt-4 text-center">
        <h1 className="text-3xl font-extrabold tracking-tight">
          both<span className="text-rose">·</span>swiped
        </h1>
        <p className="mt-1 text-ink-soft">Pick a film together, tonight.</p>
      </header>

      {loadingRefs ? (
        <p className="py-10 text-center text-ink-soft">Loading options…</p>
      ) : refError ? (
        <p className="rounded-2xl bg-rose/10 px-4 py-3 text-center text-rose-deep">
          {refError}
        </p>
      ) : (
        <>
          <section className="flex flex-col gap-3">
            <Field
              label="Your name"
              value={hostName}
              onChange={setHostName}
              placeholder="e.g. kashish"
            />
            <Field
              label="Their name"
              value={partnerName}
              onChange={setPartnerName}
              placeholder="e.g. alex"
            />
          </section>

          <section className="flex flex-col gap-3">
            <SectionLabel>Languages</SectionLabel>
            <MultiSelectChips
              options={languages.map((l) => ({ id: l.code, label: l.name }))}
              selected={pickedLangs}
              onToggle={(id) => toggle(setPickedLangs, id)}
            />
          </section>

          <section className="flex flex-col gap-3">
            <SectionLabel>Genres</SectionLabel>
            <MultiSelectChips
              options={genres.map((g) => ({ id: g.id, label: g.name }))}
              selected={pickedGenres}
              onToggle={(id) => toggle(setPickedGenres, id)}
            />
          </section>

          <section className="flex flex-col gap-3">
            <SectionLabel>Keywords</SectionLabel>
            <p className="-mt-1 text-xs text-ink-soft">
              Narrow it down by theme (zombie, heist, time travel). Pick at least
              one genre or keyword.
            </p>
            <KeywordPicker
              selected={pickedKeywords}
              onAdd={(k) =>
                setPickedKeywords((prev) =>
                  prev.some((p) => p.id === k.id) ? prev : [...prev, k],
                )
              }
              onRemove={(id) =>
                setPickedKeywords((prev) => prev.filter((p) => p.id !== id))
              }
            />
          </section>

          {formError && (
            <p className="rounded-2xl bg-rose/10 px-4 py-3 text-center text-sm text-rose-deep">
              {formError}
            </p>
          )}

          <button
            type="button"
            disabled={!canSubmit}
            onClick={handleCreate}
            className="sticky bottom-4 mt-2 rounded-full bg-rose px-6 py-4 text-lg font-extrabold text-white shadow-lg shadow-rose/30 transition active:scale-95 disabled:cursor-not-allowed disabled:bg-ink/20 disabled:shadow-none"
          >
            {submitting ? "Creating…" : "Create our session"}
          </button>
        </>
      )}
    </main>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-sm font-semibold text-ink-soft">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        autoCapitalize="none"
        className="rounded-2xl border border-ink/15 bg-surface/80 px-4 py-3 text-lg outline-none focus:border-rose"
      />
    </label>
  );
}

/* Type-ahead keyword search with removable selected chips. Debounced so a fast
   typist doesn't fire a request per keystroke; results that are already picked
   are filtered out of the suggestions. */
function KeywordPicker({
  selected,
  onAdd,
  onRemove,
}: {
  selected: KeywordOption[];
  onAdd: (k: KeywordOption) => void;
  onRemove: (id: number) => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<KeywordOption[]>([]);
  const [searching, setSearching] = useState(false);

  // Only the debounced fetch lives in the effect; it updates state inside the
  // timer callback (never synchronously), so it can't cascade renders. The
  // blank-query reset happens in the input handler below, where it belongs.
  useEffect(() => {
    const q = query.trim();
    if (!q) return;
    const timer = setTimeout(() => {
      searchKeywords(q)
        .then(setResults)
        .catch(() => setResults([]))
        .finally(() => setSearching(false));
    }, 300);
    return () => clearTimeout(timer);
  }, [query]);

  const trimmed = query.trim();
  const pickedIds = new Set(selected.map((k) => k.id));
  // Gate on the live query so a stale in-flight result never flashes once cleared.
  const suggestions = trimmed
    ? results.filter((r) => !pickedIds.has(r.id)).slice(0, 8)
    : [];

  return (
    <div className="flex flex-col gap-2">
      <input
        value={query}
        onChange={(e) => {
          const v = e.target.value;
          setQuery(v);
          if (v.trim()) setSearching(true);
          else {
            setResults([]);
            setSearching(false);
          }
        }}
        placeholder="Search keywords…"
        autoCapitalize="none"
        className="rounded-2xl border border-ink/15 bg-surface/80 px-4 py-3 text-base outline-none focus:border-rose"
      />

      {query.trim() && (
        <div className="flex flex-wrap gap-2">
          {searching && <span className="text-sm text-ink-soft">Searching…</span>}
          {!searching && suggestions.length === 0 && (
            <span className="text-sm text-ink-soft">No matches.</span>
          )}
          {suggestions.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => {
                onAdd(r);
                setQuery("");
                setResults([]);
                setSearching(false);
              }}
              className="rounded-full border border-rose/40 bg-surface px-3 py-1.5 text-sm font-medium text-rose-deep active:scale-95"
            >
              + {r.name}
            </button>
          ))}
        </div>
      )}

      {selected.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {selected.map((k) => (
            <button
              key={k.id}
              type="button"
              onClick={() => onRemove(k.id)}
              className="rounded-full bg-rose px-3 py-1.5 text-sm font-semibold text-white active:scale-95"
            >
              {k.name} ✕
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function SectionLabel({ children }: { children: ReactNode }) {
  return (
    <span className="text-sm font-bold uppercase tracking-wide text-ink-soft">
      {children}
    </span>
  );
}
