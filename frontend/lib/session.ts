/*
 * Who-am-I for a given session, persisted in the browser.
 *
 * There is no login (SPEC section 1), so a phone's "identity" is just the
 * session id + the user id it is swiping as. We keep it in localStorage so a
 * refresh (or coming back later) drops you straight back into your deck instead
 * of the setup screen. The partner's phone gets its identity from the share
 * link's query string and then persists it here too.
 */

export type Identity = {
  sessionId: number;
  userId: number;
  name: string;
  partnerName: string;
};

const KEY = "both-swiped:identity";

export function saveIdentity(identity: Identity): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(KEY, JSON.stringify(identity));
}

export function loadIdentity(): Identity | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Identity;
  } catch {
    return null;
  }
}

export function clearIdentity(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(KEY);
}

/*
 * Swipe progress for a session, kept per phone. We store the index of the next
 * card to show so leaving for the matches screen and coming back resumes where
 * you left off instead of restarting at the first film. This is a local
 * convenience only: the server stays the source of truth for the swipes
 * themselves, so losing this value (cleared storage, a different phone) just
 * restarts the deck and at worst re-shows a card or two.
 */
const PROGRESS_KEY = "both-swiped:progress";

function progressKey(sessionId: number, userId: number): string {
  return `${PROGRESS_KEY}:${sessionId}:${userId}`;
}

export function saveProgress(
  sessionId: number,
  userId: number,
  index: number,
): void {
  if (typeof window === "undefined") return;
  // One-way: you only ever swipe forward, so progress must only ever increase.
  // This stops a stray early value (e.g. a 0 saved during a split-second load
  // before identity resolves) from clobbering your real place and sending you
  // back to re-swipe cards you've already decided on.
  const key = progressKey(sessionId, userId);
  const stored = Number.parseInt(localStorage.getItem(key) ?? "", 10);
  const furthest = Number.isFinite(stored) ? Math.max(stored, index) : index;
  localStorage.setItem(key, String(furthest));
}

export function loadProgress(sessionId: number, userId: number | null): number {
  if (typeof window === "undefined" || userId === null) return 0;
  const raw = localStorage.getItem(progressKey(sessionId, userId));
  const parsed = raw === null ? 0 : Number.parseInt(raw, 10);
  // Guard against a corrupt/negative value: fall back to the start of the deck.
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
}

/*
 * The absolute link the host sends to their partner. It carries the session id
 * (in the path) plus the partner's user id and name (in the query) so the second
 * phone knows exactly who it is the moment it opens the link.
 */
export function buildShareLink(
  sessionId: number,
  partnerUserId: number,
  partnerName: string,
  hostName: string,
): string {
  const origin =
    typeof window !== "undefined" ? window.location.origin : "";
  const params = new URLSearchParams({
    u: String(partnerUserId),
    name: partnerName,
    from: hostName,
  });
  return `${origin}/s/${sessionId}/swipe?${params.toString()}`;
}
