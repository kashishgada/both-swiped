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
