/*
 * TypeScript mirrors of the backend's Pydantic response models (backend/app/schemas.py).
 * Keeping these in one file means every component shares one source of truth for
 * the API's shapes; if the backend changes, this is the single place to update.
 */

export type User = {
  id: number;
  name: string;
};

export type LanguageOption = {
  code: string;
  name: string;
};

export type GenreOption = {
  id: number;
  name: string;
};

/* One keyword match from GET /keywords/search (and a film's detail keywords). */
export type KeywordOption = {
  id: number;
  name: string;
};

/* A film in the non-destructive "browse by keyword" list (GET /keywords/{id}/films). */
export type KeywordFilm = {
  tmdb_id: number;
  title: string;
  original_language: string;
  release_date: string | null;
  overview: string;
  poster_path: string | null;
  vote_average: number;
  vote_count: number;
};

/* One film as served inside a deck (GET /sessions/{id}/deck). */
export type DeckFilm = {
  position: number;
  tmdb_id: number;
  title: string;
  original_language: string;
  release_date: string | null;
  overview: string;
  poster_path: string | null;
  vote_average: number;
  vote_count: number;
};

export type SessionResponse = {
  session_id: number;
  deck: DeckFilm[];
  warning: string | null;
};

export type DeckResponse = {
  session_id: number;
  deck: DeckFilm[];
};

/* Lazy detail (GET /sessions/{id}/films/{tmdb_id}): adds runtime + keywords. */
export type FilmDetail = {
  tmdb_id: number;
  title: string;
  original_language: string;
  release_date: string | null;
  overview: string;
  poster_path: string | null;
  vote_average: number;
  vote_count: number;
  runtime: number | null;
  /* {id, name} pairs: the id lets the UI browse related films by keyword (#4). */
  keywords: KeywordOption[];
  /* YouTube video key for a trailer, or null if TMDB has none. Optional here
     until the backend starts returning it (see detail endpoint). */
  trailer_key?: string | null;
};

export type SwipeDecision = "like" | "pass";

export type SwipeResult = {
  matched: boolean;
};

/* A matched film (GET /sessions/{id}/matches): no position, plus a watched flag. */
export type MatchFilm = {
  tmdb_id: number;
  title: string;
  original_language: string;
  release_date: string | null;
  overview: string;
  poster_path: string | null;
  vote_average: number;
  vote_count: number;
  watched: boolean;
};

export type MatchesResponse = {
  session_id: number;
  matches: MatchFilm[];
};
