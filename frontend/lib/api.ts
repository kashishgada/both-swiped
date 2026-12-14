/*
 * The one place the frontend talks to the FastAPI backend.
 *
 * Every call goes to a relative `/api/...` path. In development next.config.js
 * rewrites `/api/:path*` to http://localhost:8000/:path* , so there is no CORS
 * and no hardcoded host here. CLAUDE.md hard rule 3: all application logic lives
 * in FastAPI; this module only shuttles JSON to and from it.
 */

import type {
  DeckResponse,
  FilmDetail,
  GenreOption,
  KeywordFilm,
  KeywordOption,
  LanguageOption,
  MatchesResponse,
  SessionResponse,
  SwipeDecision,
  SwipeResult,
  User,
} from "./types";

/* Thrown for any non-2xx response so callers can show a friendly message. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  if (!response.ok) {
    // FastAPI puts a human-readable reason in `detail`; fall back to the status.
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON error body: keep the generic message */
    }
    throw new ApiError(response.status, detail);
  }

  // 204-style empty bodies are possible; guard the JSON parse.
  const text = await response.text();
  return (text ? JSON.parse(text) : null) as T;
}

/* --- Reference data (for the setup pickers) ------------------------------- */

export function getLanguages(): Promise<LanguageOption[]> {
  return request<LanguageOption[]>("/languages");
}

export function getGenres(): Promise<GenreOption[]> {
  return request<GenreOption[]>("/genres");
}

/* Type-ahead keyword search for the setup picker (e.g. "zombie"). */
export function searchKeywords(query: string): Promise<KeywordOption[]> {
  return request<KeywordOption[]>(`/keywords/search?q=${encodeURIComponent(query)}`);
}

/* Films tagged with a keyword, for the non-destructive browse view (#4). */
export function getKeywordFilms(keywordId: number): Promise<KeywordFilm[]> {
  return request<KeywordFilm[]>(`/keywords/${keywordId}/films`);
}

/* --- Users & sessions ----------------------------------------------------- */

export function createOrGetUser(name: string): Promise<User> {
  return request<User>("/users", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export function createSession(
  userIds: [number, number],
  languages: string[],
  genreIds: number[],
  keywordIds: number[] = [],
): Promise<SessionResponse> {
  return request<SessionResponse>("/sessions", {
    method: "POST",
    body: JSON.stringify({
      user_ids: userIds,
      languages,
      genre_ids: genreIds,
      keyword_ids: keywordIds,
    }),
  });
}

export function getDeck(sessionId: number): Promise<DeckResponse> {
  return request<DeckResponse>(`/sessions/${sessionId}/deck`);
}

export function getFilmDetail(
  sessionId: number,
  tmdbId: number,
): Promise<FilmDetail> {
  return request<FilmDetail>(`/sessions/${sessionId}/films/${tmdbId}`);
}

/* --- Swiping & matches ---------------------------------------------------- */

export function postSwipe(
  sessionId: number,
  userId: number,
  tmdbId: number,
  decision: SwipeDecision,
): Promise<SwipeResult> {
  return request<SwipeResult>(`/sessions/${sessionId}/swipes`, {
    method: "POST",
    body: JSON.stringify({ user_id: userId, tmdb_id: tmdbId, decision }),
  });
}

export function getMatches(sessionId: number): Promise<MatchesResponse> {
  return request<MatchesResponse>(`/sessions/${sessionId}/matches`);
}

export function markWatched(sessionId: number, tmdbId: number): Promise<unknown> {
  return request(`/sessions/${sessionId}/matches/${tmdbId}/watched`, {
    method: "POST",
  });
}
